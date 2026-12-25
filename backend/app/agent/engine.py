"""Iterative tool-calling agent engine.

Loop: LLM -> (validated tool calls -> registered tools -> validated envelopes -> LLM)* -> validated FinalResponse.
Every decision is taken from structured API fields (tool_calls / content / refusal / finish_reason) and from
Pydantic validation of the JSON content — never from searching free text.
"""
from __future__ import annotations

import json
import math
import time
import uuid
from typing import Any

from pydantic import ValidationError

from .. import db
from ..config import Settings
from ..data_store import load_transactions
from ..schemas import (
    AgentDecision,
    ChatResponse,
    FinalResponse,
    RenderableChart,
    ResolvedEvidence,
    ResolvedInsight,
    ResolvedTable,
    ResponseStatus,
    ResponseType,
    ToolError,
    ToolErrorCode,
    ToolResponse,
    ToolStatus,
    TraceStep,
)
from ..tools import REGISTRY, ToolContext, execute_tool, strict_schema
from .llm_provider import LLMProvider, LLMProviderError, ToolDefinition
from .prompts import FORMAT_RETRY_MESSAGE, build_system_prompt

MAX_TOOL_CONTENT_CHARS = 14000
FINAL_SCHEMA = strict_schema(FinalResponse)
TOOL_DEFINITIONS = [ToolDefinition(**spec.definition()) for spec in REGISTRY.values()]


def _reason_of(raw_arguments: Any) -> str | None:
    try:
        args = json.loads(raw_arguments) if isinstance(raw_arguments, str) else raw_arguments
    except (TypeError, json.JSONDecodeError):
        return None
    reason = args.get("reason") if isinstance(args, dict) else None
    return reason.strip() if isinstance(reason, str) and reason.strip() else None


def _preview(data: Any, max_items: int = 8) -> Any:
    """Tool result for the reasoning chain: the real data, with long lists cut to max_items plus a count."""
    if isinstance(data, dict):
        return {k: _preview(v, max_items) for k, v in data.items()}
    if isinstance(data, list):
        out = [_preview(v, max_items) for v in data[:max_items]]
        if len(data) > max_items:
            out.append(f"... {len(data) - max_items} more")
        return out
    return data


def _numbers(obj: Any, out: list[float]) -> list[float]:
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        if math.isfinite(obj):
            out.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            _numbers(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _numbers(v, out)
    return out


def _value_matches(value: float, candidates: list[float]) -> bool:
    for c in candidates:
        for v in (value, -value):
            if abs(v - c) <= max(0.011, abs(c) * 0.005):
                return True
    return False


def _compact_tool_content(resp: ToolResponse) -> str:
    text = resp.model_dump_json()
    if len(text) <= MAX_TOOL_CONTENT_CHARS:
        return text
    # trim the largest list inside data until it fits; tell the model it was truncated
    data = json.loads(json.dumps(resp.data))
    meta = dict(resp.metadata, truncated_for_context=True)
    while len(json.dumps(data)) > MAX_TOOL_CONTENT_CHARS - 1500:
        lists = [(k, v) for k, v in data.items() if isinstance(v, list) and len(v) > 3]
        if not lists:
            break
        k, v = max(lists, key=lambda kv: len(json.dumps(kv[1])))
        data[k] = v[: max(3, len(v) // 2)]
    return json.dumps({**resp.model_dump(mode="json"), "data": data, "metadata": meta})


class AgentEngine:
    def __init__(self, settings: Settings, provider: LLMProvider):
        self.s = settings
        self.provider = provider

    # ------------------------------------------------------------------ history

    def _history(self, conversation_id: str) -> list[dict[str, Any]]:
        """All past interaction of the conversation: every earlier question, model turn, tool call, tool result
        and final answer, in order (the last AGENT_HISTORY_TURNS questions)."""
        turns = self.s.agent_history_turns
        if turns == 0:
            return []
        with db.get_conn() as c:
            run_ids = [r["run_id"] for r in c.execute(
                "SELECT run_id, MIN(id) AS first FROM transcript WHERE conversation_id=? GROUP BY run_id ORDER BY first DESC LIMIT ?",
                (conversation_id, turns))]
            if run_ids:
                marks = ",".join("?" * len(run_ids))
                rows = c.execute(f"SELECT message FROM transcript WHERE run_id IN ({marks}) ORDER BY id", run_ids).fetchall()
                return [self.provider.deserialize_message(r["message"]) for r in rows]
        return self._summary_history(conversation_id, turns)

    def _save_transcript(self, conversation_id: str, run_id: str, messages: list[dict[str, Any]]) -> None:
        now = db.utcnow()
        with db.get_conn() as c:
            c.executemany("INSERT INTO transcript(conversation_id, run_id, message, created_at) VALUES (?,?,?,?)",
                          [(conversation_id, run_id, self.provider.serialize_message(m), now) for m in messages])

    def _summary_history(self, conversation_id: str, turns: int) -> list[dict[str, Any]]:
        """Fallback for conversations saved before transcripts existed: questions + short answer summaries."""
        with db.get_conn() as c:
            rows = c.execute("SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
                             (conversation_id, turns * 2)).fetchall()
        msgs: list[dict[str, Any]] = []
        for r in reversed(rows):
            if r["role"] == "user":
                msgs.append({"role": "user", "content": r["content"]})
            else:
                try:
                    prev = json.loads(r["content"])
                    compact = {"summary": prev.get("summary"),
                               "insights": [{"title": i["title"], "evidence": i["evidence"]} for i in prev.get("insights", [])][:6]}
                    msgs.append({"role": "assistant", "content": "Previous answer (for context): " + json.dumps(compact)})
                except (json.JSONDecodeError, KeyError, TypeError):
                    continue
        return msgs

    def _save_turn(self, conversation_id: str, question: str, final: FinalResponse) -> None:
        now = db.utcnow()
        with db.get_conn() as c:
            c.execute("INSERT OR IGNORE INTO conversations(conversation_id, created_at) VALUES (?,?)", (conversation_id, now))
            c.execute("INSERT INTO messages(conversation_id, role, content, created_at) VALUES (?,?,?,?)", (conversation_id, "user", question, now))
            c.execute("INSERT INTO messages(conversation_id, role, content, created_at) VALUES (?,?,?,?)",
                      (conversation_id, "assistant", final.model_dump_json(), now))

    # ------------------------------------------------------------------ run

    def run(self, question: str, conversation_id: str | None) -> ChatResponse:
        conversation_id = conversation_id or f"CONV-{uuid.uuid4().hex[:10]}"
        run_id = f"RUN-{uuid.uuid4().hex[:10]}"
        started = time.perf_counter()
        db.log_agent_run(run_id, conversation_id, question)
        df = load_transactions()
        ctx = ToolContext(df=df, currency=self.s.currency, run_id=run_id)
        trace: list[TraceStep] = []

        if df.empty:
            final = self._system_final(ResponseStatus.unable_to_answer, ResponseType.error,
                                       "No transactions have been uploaded yet. Upload a CSV file first.", [])
            return self._finish(conversation_id, run_id, question, final, ctx, trace, 0, 0, started, save=False)

        messages: list[dict[str, Any]] = [{"role": "system", "content": build_system_prompt(df, self.s.currency)}]
        messages += self._history(conversation_id)
        run_start = len(messages)  # everything from here on is this run's interaction
        messages.append({"role": "user", "content": question})

        final: FinalResponse | None = None
        iterations = tool_calls = format_retries = 0
        step = 0
        error_note: str | None = None

        while iterations < self.s.agent_max_iterations:
            iterations += 1
            budget_left = self.s.agent_max_tool_calls - tool_calls
            force_final = budget_left <= 0 or iterations == self.s.agent_max_iterations
            if force_final and iterations > 1:
                messages.append({"role": "user", "content": "Tool budget/iteration limit reached. Respond now with the final JSON "
                                 "using only the evidence already gathered; note missing analyses in limitations."})
            try:
                turn = self.provider.complete(messages, TOOL_DEFINITIONS, FINAL_SCHEMA, "none" if force_final else "auto")
            except LLMProviderError as exc:
                error_note = str(exc)
                step += 1
                trace.append(TraceStep(step=step, iteration=iterations, kind="llm", decision=AgentDecision.unable_to_answer,
                                       duration_ms=0, summary=error_note))
                break

            # ---- decide from structured fields
            if turn.tool_calls:
                decision = AgentDecision.tool_call
            elif turn.refusal:
                decision = AgentDecision.refusal
            elif turn.content is None or turn.finish_reason in ("length", "malformed"):
                decision = AgentDecision.malformed_response
            else:
                decision = AgentDecision.final_response  # provisional, confirmed by validation below

            parsed: FinalResponse | None = None
            validation_errors: str | None = None
            if decision == AgentDecision.final_response:
                try:
                    parsed = FinalResponse.model_validate_json(turn.content or "")
                    decision = {ResponseStatus.needs_clarification: AgentDecision.clarification,
                                ResponseStatus.unable_to_answer: AgentDecision.unable_to_answer}.get(parsed.status, AgentDecision.final_response)
                except ValidationError as exc:
                    decision = AgentDecision.malformed_response
                    validation_errors = json.dumps(exc.errors(include_url=False, include_context=False)[:8], default=str)

            step += 1
            db.log_llm_call(run_id, iterations, self.provider.model, decision.value, turn.finish_reason,
                            turn.prompt_tokens, turn.completion_tokens, turn.duration_ms)
            trace.append(TraceStep(step=step, iteration=iterations, kind="llm", decision=decision, duration_ms=turn.duration_ms,
                                   summary=f"{len(turn.tool_calls)} tool call(s) requested" if turn.tool_calls else
                                   (turn.refusal or validation_errors or (parsed.status.value if parsed else turn.finish_reason))))

            if decision == AgentDecision.tool_call:
                messages.append(turn.assistant_message)
                for call in turn.tool_calls:
                    t0 = time.perf_counter()
                    if tool_calls >= self.s.agent_max_tool_calls:
                        resp = ToolResponse(status=ToolStatus.error, tool_name=call.name, execution_id=ctx.next_execution_id(),
                                            data=None, metadata={}, error=ToolError(code=ToolErrorCode.LIMIT_EXCEEDED,
                                            message=f"Tool call limit ({self.s.agent_max_tool_calls}) reached for this request."))
                        args = None
                    else:
                        tool_calls += 1
                        resp, args = execute_tool(call.name, call.arguments, ctx, self.s.agent_tool_timeout_seconds)
                    reason = _reason_of(call.arguments)
                    dur = int((time.perf_counter() - t0) * 1000)
                    db.log_tool_execution(resp.execution_id, run_id, call.name, args or call.arguments, resp.status.value,
                                          resp.error.code.value if resp.error else None, dur)
                    step += 1
                    trace.append(TraceStep(step=step, iteration=iterations, kind="tool", tool_name=call.name,
                                           execution_id=resp.execution_id, arguments=args, status=resp.status.value,
                                           decision=AgentDecision.tool_failure if resp.status == ToolStatus.error else None,
                                           error=resp.error, duration_ms=dur,
                                           summary=", ".join(d["dataset_id"] for d in resp.metadata.get("datasets", [])) or None,
                                           reason=reason, result=_preview(resp.data)))
                    messages.append(self.provider.tool_result_message(call, _compact_tool_content(resp)))
                continue

            if decision == AgentDecision.refusal:
                final = self._system_final(ResponseStatus.unable_to_answer, ResponseType.error,
                                           "The model declined to answer this request.", [turn.refusal or "Model refusal"])
                break

            if decision == AgentDecision.malformed_response:
                format_retries += 1
                if format_retries > self.s.agent_max_format_retries:
                    error_note = "The model did not return a valid structured response after retries."
                    break
                if turn.content:
                    messages.append({"role": "assistant", "content": turn.content})
                messages.append({"role": "user", "content": FORMAT_RETRY_MESSAGE.format(errors=validation_errors or f"finish_reason={turn.finish_reason}")})
                continue

            final = parsed
            break

        if final is None:
            done = [t.tool_name for t in trace if t.kind == "tool" and t.status == "success"]
            final = self._system_final(
                ResponseStatus.partial if done else ResponseStatus.unable_to_answer, ResponseType.error,
                "I couldn't complete the investigation within the configured limits." if not error_note else
                "The analysis could not be completed.",
                [error_note or f"Stopped after {iterations} iteration(s) and {tool_calls} tool call(s) without a valid final response."]
                + ([f"Tools completed: {', '.join(done)}"] if done else []),
            )
        self._save_transcript(conversation_id, run_id,
                              messages[run_start:] + [{"role": "assistant", "content": final.model_dump_json()}])
        return self._finish(conversation_id, run_id, question, final, ctx, trace, iterations, tool_calls, started,
                            save=True, error=error_note)

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _system_final(status: ResponseStatus, rtype: ResponseType, summary: str, limitations: list[str]) -> FinalResponse:
        """Engine-authored response used when the model cannot produce one. Contains no invented figures."""
        return FinalResponse(status=status, response_type=rtype, summary=summary, insights=[], charts=[], tables=[],
                             follow_up_questions=[], limitations=limitations, clarification_question=None)

    def _finish(self, conversation_id: str, run_id: str, question: str, final: FinalResponse, ctx: ToolContext,
                trace: list[TraceStep], iterations: int, tool_calls: int, started: float, save: bool,
                error: str | None = None) -> ChatResponse:
        limitations = list(final.limitations)
        successful = {r.tool_name: r for r in ctx.tool_outputs if r.status == ToolStatus.success}
        numbers_by_tool: dict[str, list[float]] = {}
        for r in ctx.tool_outputs:
            if r.status == ToolStatus.success:
                numbers_by_tool.setdefault(r.tool_name, [])
                _numbers(r.data, numbers_by_tool[r.tool_name])

        insights: list[ResolvedInsight] = []
        unverified = 0
        for ins in final.insights:
            ev = []
            for e in ins.evidence:
                ok = e.source_tool in successful and _value_matches(e.value, numbers_by_tool.get(e.source_tool, []))
                unverified += not ok
                ev.append(ResolvedEvidence(**e.model_dump(), verified=ok))
            insights.append(ResolvedInsight(title=ins.title, description=ins.description, severity=ins.severity, evidence=ev))
        if unverified:
            limitations.append(f"{unverified} evidence value(s) could not be matched exactly to a tool output (marked unverified).")

        charts: list[RenderableChart] = []
        used: set[str] = set()
        for ref in final.charts:
            spec = ctx.charts.get(ref.chart_id)
            if spec is None:
                limitations.append(f"Chart '{ref.chart_id}' was not produced by generate_chart and was omitted.")
                continue
            used.add(spec.chart_id)
            charts.append(RenderableChart(spec=spec, dataset=ctx.datasets[spec.dataset_ref]))
        for cid, spec in ctx.charts.items():  # charts the model generated but forgot to reference
            if cid not in used:
                charts.append(RenderableChart(spec=spec, dataset=ctx.datasets[spec.dataset_ref]))

        tables: list[ResolvedTable] = []
        for t in final.tables:
            ds = ctx.datasets.get(t.dataset_ref)
            if ds is None:
                limitations.append(f"Table '{t.title}' referenced unknown dataset '{t.dataset_ref}' and was omitted.")
                continue
            cols = [c for c in t.columns if c in ds.columns] or ds.columns
            n = t.max_rows or 25
            tables.append(ResolvedTable(table_id=t.table_id, title=t.title, columns=cols,
                                        column_labels={c: ds.column_labels[c] for c in cols if c in ds.column_labels},
                                        rows=[{c: r.get(c) for c in cols} for r in ds.rows[:n]], total_rows=len(ds.rows)))

        duration = int((time.perf_counter() - started) * 1000)
        if save:
            self._save_turn(conversation_id, question, final)
        db.finish_agent_run(run_id, final.status.value, iterations, tool_calls, duration, error)
        return ChatResponse(conversation_id=conversation_id, run_id=run_id, status=final.status, response_type=final.response_type,
                            summary=final.summary, insights=insights, charts=charts, tables=tables,
                            follow_up_questions=final.follow_up_questions, limitations=limitations,
                            clarification_question=final.clarification_question, trace=trace, iterations=iterations,
                            tool_calls=tool_calls, duration_ms=duration, model=getattr(self.provider, "model", "unknown"))
