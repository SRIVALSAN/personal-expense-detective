"""Export a conversation's full LLM interaction to a Markdown log.

Usage (from backend/):
    .venv\\Scripts\\python scripts\\export_llm_log.py <conversation_id> <output.md> [title]
    .venv\\Scripts\\python scripts\\export_llm_log.py --latest <output.md> [title]

Writes, in order, exactly what the model saw and said: each user query, each LLM response (tool calls with
their arguments and stated reason), each tool result as returned to the model, and the final structured answer.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db  # noqa: E402
from app.agent.prompts import build_system_prompt  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.data_store import load_transactions  # noqa: E402
from app.tools import REGISTRY  # noqa: E402


def _calls(native_json: str) -> list[dict]:
    content = json.loads(native_json)
    return [p["function_call"] for p in content.get("parts", []) if p.get("function_call")]


def export(conversation_id: str, out: Path, title: str) -> None:
    with db.get_conn() as c:
        runs = c.execute("SELECT run_id, question, outcome, iterations, tool_calls, duration_ms FROM agent_runs "
                         "WHERE conversation_id=? ORDER BY created_at", (conversation_id,)).fetchall()
        if not runs:
            raise SystemExit(f"No runs for conversation {conversation_id}")
        model = (c.execute("SELECT model FROM llm_calls WHERE run_id=? LIMIT 1", (runs[0]["run_id"],)).fetchone() or ["?"])[0]
        lines = [f"# {title}", "",
                 f"- Conversation: `{conversation_id}`",
                 f"- Model: `{model}` (Google Gemini, native function calling, VALIDATED mode)",
                 f"- Tools offered on every LLM call: {len(REGISTRY)} ({', '.join(f'`{n}`' for n in REGISTRY)})",
                 "- Every LLM call carries the system prompt, the tool declarations and **all past interaction** of the "
                 "conversation: earlier queries, LLM responses, tool calls, tool results and final answers.", ""]

        tools_used: list[str] = []
        for qi, run in enumerate(runs, 1):
            rows = c.execute("SELECT message FROM transcript WHERE run_id=? ORDER BY id", (run["run_id"],)).fetchall()
            llm_calls = c.execute("SELECT iteration, decision, prompt_tokens, completion_tokens, duration_ms FROM llm_calls "
                                  "WHERE run_id=? ORDER BY id", (run["run_id"],)).fetchall()
            lines += [f"## Query {qi}: {run['question']}", "",
                      f"Run `{run['run_id']}`: {run['outcome']}, {run['iterations']} LLM calls, {run['tool_calls']} tool calls, "
                      f"{run['duration_ms'] / 1000:.1f}s", ""]
            call_no = 0
            for r in rows:
                m = json.loads(r["message"])
                role = m["role"]
                if role == "user":
                    who = "User query" if m["content"] == run["question"] else "Engine note to the LLM"
                    lines += [f"**{who}:** {m['content']}", ""]
                elif role == "assistant" and m.get("native_json"):
                    meta = llm_calls[call_no] if call_no < len(llm_calls) else None
                    call_no += 1
                    tok = f", {meta['prompt_tokens']} prompt tokens, {meta['duration_ms']} ms" if meta and meta["prompt_tokens"] else ""
                    lines += [f"### LLM response {call_no} → tool call{tok}", ""]
                    for fc in _calls(m["native_json"]):
                        args = dict(fc.get("args") or {})
                        reason = args.pop("reason", None)
                        tools_used.append(fc["name"])
                        lines += [f"- Tool: **`{fc['name']}`**" + (f"  \n  Reason: _{reason}_" if reason else ""),
                                  "", "```json", json.dumps(args, indent=2, ensure_ascii=False), "```", ""]
                elif role == "tool":
                    lines += [f"#### Tool result: `{m['name']}`", "", "```json",
                              json.dumps(json.loads(m["content"]), indent=2, ensure_ascii=False), "```", ""]
                elif role == "assistant":
                    call_no += 1
                    try:
                        final = json.loads(m["content"])
                        body = json.dumps(final, indent=2, ensure_ascii=False)
                    except (TypeError, json.JSONDecodeError):
                        final, body = None, str(m["content"])
                    lines += [f"### LLM response {call_no} → final answer (structured JSON)", "", "```json", body, "```", ""]
            lines += ["---", ""]

        counts: dict[str, int] = {}
        for t in tools_used:
            counts[t] = counts.get(t, 0) + 1
        lines += ["## Tools used in this conversation", ""] + [f"- `{t}` ×{n}" for t, n in counts.items()] + [""]

        df = load_transactions()
        lines += ["## Appendix: system prompt (sent with every LLM call)", "", "```text",
                  build_system_prompt(df, get_settings().currency), "```", ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {out} ({len(runs)} queries, tools: {', '.join(counts)})")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    conv = sys.argv[1]
    if conv == "--latest":
        with db.get_conn() as c:
            conv = c.execute("SELECT conversation_id FROM transcript ORDER BY id DESC LIMIT 1").fetchone()[0]
    export(conv, Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "Agent conversation log")
