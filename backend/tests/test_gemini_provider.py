"""GeminiProvider tests with real google-genai types and a stubbed network call."""
import json

import pytest
from google.genai import errors, types

from app.agent.engine import FINAL_SCHEMA, TOOL_DEFINITIONS
from app.agent.llm_provider import GeminiProvider, ToolCallRequest, inline_refs
from app.config import Settings


def resp(parts=None, finish="STOP", block=None):
    if block:
        return types.GenerateContentResponse(candidates=[], prompt_feedback=types.GenerateContentResponsePromptFeedback(block_reason=block))
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=parts), finish_reason=finish)],
        usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=10, candidates_token_count=5))


def fcall(name, args, id=None):
    return types.Part(function_call=types.FunctionCall(name=name, args=args, id=id))


class Stub:
    def __init__(self, provider, script):
        self.script, self.calls = list(script), []
        provider.client = type("C", (), {"models": self})()

    def generate_content(self, model, contents, config):
        self.calls.append({"contents": contents, "config": config})
        out = self.script.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def provider(**kw):
    return GeminiProvider(Settings(gemini_api_key="test", **kw))


MESSAGES = [{"role": "system", "content": "sys"}, {"role": "user", "content": "Compare months"}]


def test_inline_refs_removes_all_refs():
    s = json.dumps(inline_refs(FINAL_SCHEMA))
    assert "$ref" not in s and "$defs" not in s
    # SDK accepts every tool schema
    types.Tool(function_declarations=[types.FunctionDeclaration(name=d.name, description=d.description,
                                                                parameters_json_schema=d.parameters) for d in TOOL_DEFINITIONS])


def test_tool_call_combined_mode_and_history_conversion():
    p = provider()
    stub = Stub(p, [resp([fcall("compare_periods", {"category": None}), fcall("get_available_date_range", {})])])
    turn = p.complete(MESSAGES, TOOL_DEFINITIONS, FINAL_SCHEMA, "auto")
    cfg = stub.calls[0]["config"]
    assert cfg.tool_config.function_calling_config.mode == "VALIDATED"
    assert cfg.response_mime_type == "application/json" and cfg.system_instruction == "sys"
    assert len(cfg.tools[0].function_declarations) == 12
    assert [c.name for c in turn.tool_calls] == ["compare_periods", "get_available_date_range"]
    assert turn.finish_reason == "tool_calls" and turn.tool_calls[0].id.startswith("gen_")

    # tool results are grouped into one user turn, by function name, after the native model content
    msgs = MESSAGES + [turn.assistant_message] + [
        p.tool_result_message(c, json.dumps({"status": "success", "tool_name": c.name})) for c in turn.tool_calls]
    _, contents = p._contents(msgs)
    assert [c.role for c in contents] == ["user", "model", "user"]
    assert [x.function_response.name for x in contents[2].parts] == ["compare_periods", "get_available_date_range"]


def test_fallback_two_phase_when_schema_and_tools_cannot_combine():
    p = provider()
    final = json.dumps({"status": "completed"})
    stub = Stub(p, [errors.ClientError(400, {"error": {"message": "tools with response mime type unsupported"}}),
                    resp([types.Part(text="Here is my analysis")]),
                    resp([types.Part(text=final)])])
    turn = p.complete(MESSAGES, TOOL_DEFINITIONS, FINAL_SCHEMA, "auto")
    assert turn.content == final and p._combined is False
    assert stub.calls[1]["config"].response_json_schema is None and stub.calls[1]["config"].tools
    assert stub.calls[2]["config"].tools is None and stub.calls[2]["config"].response_json_schema
    assert turn.prompt_tokens == 20


def test_forced_final_and_blocked_and_malformed():
    p = provider(gemini_structured_with_tools="false")
    stub = Stub(p, [resp([types.Part(text="{}")]), resp(block="SAFETY"), resp([], finish="MALFORMED_FUNCTION_CALL")])
    t1 = p.complete(MESSAGES, TOOL_DEFINITIONS, FINAL_SCHEMA, "none")
    assert stub.calls[0]["config"].tools is None and t1.content == "{}"
    t2 = p.complete(MESSAGES, TOOL_DEFINITIONS, FINAL_SCHEMA, "auto")
    assert t2.refusal and t2.finish_reason == "blocked"
    t3 = p.complete(MESSAGES, TOOL_DEFINITIONS, FINAL_SCHEMA, "auto")
    assert t3.content is None and t3.finish_reason == "malformed"


def test_api_error_becomes_provider_error():
    from app.agent.llm_provider import LLMProviderError
    p = provider(gemini_structured_with_tools="true")
    Stub(p, [errors.ClientError(429, {"error": {"message": "quota"}})])
    with pytest.raises(LLMProviderError):
        p.complete(MESSAGES, TOOL_DEFINITIONS, FINAL_SCHEMA, "auto")


def test_missing_key():
    from app.agent.llm_provider import LLMProviderError
    with pytest.raises(LLMProviderError):
        GeminiProvider(Settings(gemini_api_key=None))
    assert ToolCallRequest  # imported for completeness


def test_errors_are_concise_for_users():
    from app.agent.llm_provider import LLMProviderError
    p = provider(gemini_structured_with_tools="true")
    Stub(p, [errors.ClientError(429, {"error": {"code": 429, "message": "You exceeded your quota.\n* details...", "status": "RESOURCE_EXHAUSTED",
                                                 "details": [{"@type": "x"}]}})])
    with pytest.raises(LLMProviderError) as ei:
        p.complete(MESSAGES, TOOL_DEFINITIONS, FINAL_SCHEMA, "auto")
    msg = str(ei.value)
    assert msg.startswith("Gemini rate limit") and "details" not in msg and "@type" not in msg


def test_native_content_survives_storage_round_trip():
    p = provider()
    native = types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(
        id="call_1", name="compare_periods", args={"category": "Food"}), thought_signature=b"\x01\x02sig")])
    msg = {"role": "assistant", "content": None, "native": native}
    back = p.deserialize_message(p.serialize_message(msg))
    assert back["native"] == native and back["native"].parts[0].thought_signature == b"\x01\x02sig"
