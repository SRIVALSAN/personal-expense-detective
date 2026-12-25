"""Agent-loop tests with a scripted fake provider (no network)."""
import json

from app.agent.engine import AgentEngine
from app.agent.llm_provider import LLMProvider, LLMTurn, ToolCallRequest
from app.config import Settings
from app.schemas import AgentDecision


class ScriptedProvider(LLMProvider):
    model = "fake-model"

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def complete(self, messages, tools, response_schema, tool_choice):
        self.calls.append({"messages": list(messages), "tool_choice": tool_choice})
        step = self.script.pop(0)
        out = step(messages) if callable(step) else step
        if isinstance(out, list):  # tool calls
            calls = [ToolCallRequest(id=f"call_{i}", name=n, arguments=json.dumps(a)) for i, (n, a) in enumerate(out)]
            return LLMTurn(tool_calls=calls, content=None, refusal=None, finish_reason="tool_calls",
                           assistant_message={"role": "assistant", "content": None, "tool_calls": [
                               {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}} for c in calls]})
        return LLMTurn(tool_calls=[], content=out, refusal=None, finish_reason="stop", assistant_message={"role": "assistant", "content": out})


def settings(**kw):
    return Settings(gemini_api_key="x", **kw)


CMP = {"period_1": {"label": "November", "start_date": "2026-11-01", "end_date": "2026-11-30"},
       "period_2": {"label": "December", "start_date": "2026-12-01", "end_date": "2026-12-31"}, "category": None}


def last_tool_payload(messages, name):
    for msg in reversed(messages):
        if msg.get("role") == "tool":
            p = json.loads(msg["content"])
            if p["tool_name"] == name:
                return p
    raise AssertionError(name)


def final_json(messages):
    cmp = last_tool_payload(messages, "compare_periods")
    chart = last_tool_payload(messages, "generate_chart")["data"]["chart"]
    chart = {**chart, "series": [{"name": s["name"], "data_key": s["data_key"]} for s in chart["series"]]}
    return json.dumps({
        "status": "completed", "response_type": "comparison",
        "summary": "December spending rose.",
        "insights": [{"title": "Expenses up", "description": "More shopping", "severity": "high", "evidence": [
            {"metric": "Expense difference", "value": cmp["data"]["expense_difference"], "unit": "INR", "source_tool": "compare_periods"},
            {"metric": "Made up", "value": 123456.78, "unit": "INR", "source_tool": "compare_periods"}]}],
        "charts": [{k: chart[k] for k in ("chart_id", "chart_type", "title", "description", "dataset_ref", "x_axis", "y_axis", "series")},
                   {**{k: chart[k] for k in ("chart_type", "title", "description", "dataset_ref", "x_axis", "y_axis", "series")}, "chart_id": "chart_fake"}],
        "tables": [{"table_id": "t1", "title": "Categories", "dataset_ref": cmp["metadata"]["datasets"][0]["dataset_id"],
                    "columns": ["category", "difference"], "max_rows": 3}],
        "follow_up_questions": ["Drill into shopping?"], "limitations": [], "clarification_question": None,
    })


def chart_call(messages):
    ds = last_tool_payload(messages, "compare_periods")["metadata"]["datasets"][0]["dataset_id"]
    return [("generate_chart", {"chart_type": "bar", "title": "Nov vs Dec", "description": "d", "dataset_ref": ds, "x_axis": "category",
                                "y_axis": None, "series": [{"name": "November", "data_key": "period_1"},
                                                           {"name": "December", "data_key": "period_2"}],
                                "group_by": None, "stacked": False, "sort": "desc", "max_points": 8,
                                "color_mode": "change_direction", "change_key": "difference", "increase_is": "bad"})]


def test_iterative_loop_with_chart_and_grounding(loaded):
    provider = ScriptedProvider([
        [("get_available_date_range", {})],
        [("compare_periods", CMP)],
        chart_call,
        "this is not json",  # malformed -> controlled retry
        final_json,
    ])
    resp = AgentEngine(settings(), provider).run("Why did I spend more this month?", None)
    assert resp.status == "completed" and resp.tool_calls == 3 and resp.iterations == 5
    decisions = [t.decision for t in resp.trace if t.kind == "llm"]
    assert decisions == [AgentDecision.tool_call] * 3 + [AgentDecision.malformed_response, AgentDecision.final_response]
    ev = resp.insights[0].evidence
    assert ev[0].verified is True and ev[1].verified is False
    assert len(resp.charts) == 1 and resp.charts[0].dataset.rows  # fake chart dropped, real one resolved with data
    assert any("chart_fake" in lim for lim in resp.limitations)
    assert resp.tables[0].columns == ["category", "difference"] and len(resp.tables[0].rows) == 3
    assert resp.tables[0].column_labels == {"difference": "Change (December − November)"}
    # colours come from the app palette in fixed order, never from the model
    spec = resp.charts[0].spec
    assert spec.color_mode == "change_direction" and spec.baseline_series == "period_1" and spec.increase_is == "bad"
    assert [s.color for s in spec.series] == ["#9aa3ae", None]  # baseline grey; compared bars coloured per row by the app

    # follow-up reuses conversation context
    p2 = ScriptedProvider([json.dumps({"status": "needs_clarification", "response_type": "clarification", "summary": "Which month?",
                                       "insights": [], "charts": [], "tables": [], "follow_up_questions": [], "limitations": [],
                                       "clarification_question": "Which month do you mean?"})])
    r2 = AgentEngine(settings(), p2).run("And the one before?", resp.conversation_id)
    assert r2.status == "needs_clarification"
    roles = [m["role"] for m in p2.calls[0]["messages"]]
    assert roles[:3] == ["system", "user", "assistant"]


def test_limits_force_final(loaded):
    many = [("get_available_categories", {})] * 5
    provider = ScriptedProvider([many, many, many, "{}", "{}", "{}"])
    resp = AgentEngine(settings(agent_max_tool_calls=12, agent_max_iterations=4, agent_max_format_retries=1), provider).run("q", None)
    assert resp.tool_calls == 12
    assert any(t.error and t.error.code == "LIMIT_EXCEEDED" for t in resp.trace)
    assert provider.calls[-1]["tool_choice"] == "none"
    assert resp.status in ("partial", "unable_to_answer") and resp.insights == []


def test_no_data_short_circuits():
    provider = ScriptedProvider([])
    resp = AgentEngine(settings(), provider).run("anything", None)
    assert resp.status == "unable_to_answer" and provider.calls == []


def test_follow_up_carries_full_past_interaction_and_trace_shows_reason_and_result(loaded):
    final = {"status": "completed", "response_type": "analysis", "summary": "ok", "insights": [], "charts": [], "tables": [],
             "follow_up_questions": [], "limitations": [], "clarification_question": None}
    p1 = ScriptedProvider([[("get_transaction_summary", {"reason": "Need overall totals", "start_date": None,
                                                          "end_date": None, "account": None})], json.dumps(final)])
    r1 = AgentEngine(settings(), p1).run("Give me a summary", None)
    tool_step = next(t for t in r1.trace if t.kind == "tool")
    assert tool_step.reason == "Need overall totals"
    assert tool_step.result["transaction_count"] == 203  # real tool output shown in the chain
    assert "reason" not in (tool_step.arguments or {})  # stripped before the tool ran

    p2 = ScriptedProvider([json.dumps({**final, "summary": "follow-up"})])
    AgentEngine(settings(), p2).run("And what about December?", r1.conversation_id)
    sent = p2.calls[0]["messages"]
    roles = [m["role"] for m in sent]
    # system, Q1, model tool call, tool result, final answer 1, Q2
    assert roles == ["system", "user", "assistant", "tool", "assistant", "user"]
    assert sent[1]["content"] == "Give me a summary" and sent[-1]["content"] == "And what about December?"
    assert sent[2]["tool_calls"][0]["function"]["name"] == "get_transaction_summary"
    assert json.loads(sent[3]["content"])["data"]["transaction_count"] == 203
    assert json.loads(sent[4]["content"])["summary"] == "ok"
