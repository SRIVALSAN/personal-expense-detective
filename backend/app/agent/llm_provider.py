"""Modular LLM provider layer (Google Gemini).

The agent engine talks only to ``LLMProvider`` using a neutral message list:

    {"role": "system" | "user", "content": str}
    {"role": "assistant", "content": str | None, "native": <provider object or None>}
    {"role": "tool", "tool_call_id": str, "name": str, "content": <JSON string>}

Each provider maps that onto its SDK and returns an ``LLMTurn`` built from the API's *structured* fields
(function calls, text, finish reason, block reason) — never from keyword-matching free text.
To add another provider, subclass ``LLMProvider`` and register it in ``get_provider``.
"""
from __future__ import annotations

import copy
import json
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from ..config import Settings

log = logging.getLogger(__name__)


class LLMProviderError(RuntimeError):
    pass


@dataclass
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema (all properties required, nullable optionals, no extra properties)


@dataclass
class ToolCallRequest:
    id: str
    name: str
    arguments: str  # raw JSON string exactly as produced by the model


@dataclass
class LLMTurn:
    tool_calls: list[ToolCallRequest]
    content: str | None
    refusal: str | None
    finish_reason: str | None  # normalised: "stop" | "tool_calls" | "length" | "malformed" | "blocked" | raw value
    assistant_message: dict[str, Any]
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    duration_ms: int = 0
    raw: Any = field(default=None, repr=False)


class LLMProvider(ABC):
    model: str

    @abstractmethod
    def complete(self, messages: list[dict[str, Any]], tools: list[ToolDefinition], response_schema: dict[str, Any],
                 tool_choice: Literal["auto", "none"]) -> LLMTurn: ...

    @staticmethod
    def tool_result_message(call: ToolCallRequest, content: str) -> dict[str, Any]:
        return {"role": "tool", "tool_call_id": call.id, "name": call.name, "content": content}

    def serialize_message(self, message: dict[str, Any]) -> str:
        """JSON for storing a conversation message (providers override this for native SDK objects)."""
        return json.dumps(message, default=str)

    def deserialize_message(self, data: str) -> dict[str, Any]:
        return json.loads(data)


# --------------------------------------------------------------------------- schema helpers


def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of ``schema`` with every local ``$ref`` inlined and ``$defs`` removed (non-recursive schemas)."""
    defs = schema.get("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(n) for n in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            name = node["$ref"].split("/")[-1]
            return walk(copy.deepcopy(defs[name]))
        return {k: walk(v) for k, v in node.items() if k != "$defs"}

    return walk(schema)


# --------------------------------------------------------------------------- Gemini


_FINISH_MAP = {
    "STOP": "stop", "MAX_TOKENS": "length", "MALFORMED_FUNCTION_CALL": "malformed", "MALFORMED_RESPONSE": "malformed",
    "UNEXPECTED_TOOL_CALL": "malformed", "SAFETY": "blocked", "PROHIBITED_CONTENT": "blocked", "BLOCKLIST": "blocked",
    "SPII": "blocked", "RECITATION": "blocked",
}

FINALIZE_INSTRUCTION = (
    "Now produce your final response as JSON matching the required response schema. Use only values that appear "
    "in the tool results above; do not invent numbers."
)


class GeminiProvider(LLMProvider):
    """Google Gemini via the google-genai SDK.

    * Tools are declared with ``parameters_json_schema`` and called in ``VALIDATED`` mode, so function-call
      arguments are constrained to the schema (Gemini's counterpart of strict mode). Arguments are still
      re-validated with Pydantic by the tool executor.
    * The final answer uses ``response_mime_type=application/json`` + ``response_json_schema`` (FinalResponse).
    * Models that cannot combine tools with a response schema in one call are handled transparently: when the
      model answers with text instead of a tool call, a second, tool-free call produces the schema-constrained JSON.
    """

    def __init__(self, settings: Settings):
        if not settings.gemini_api_key:
            raise LLMProviderError("GEMINI_API_KEY is not set. Add it to backend/.env (see .env.example).")
        from google import genai
        from google.genai import types

        self.types = types
        self.client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                timeout=int(settings.llm_request_timeout_seconds * 1000),
                retry_options=types.HttpRetryOptions(attempts=settings.llm_max_api_retries + 1),
            ),
        )
        self.model = settings.gemini_model
        self.temperature = settings.llm_temperature
        self.thinking_budget = settings.gemini_thinking_budget
        mode = settings.gemini_structured_with_tools.lower()
        # None = auto-detect on first use; True/False = forced
        self._combined: bool | None = None if mode == "auto" else mode in ("true", "1", "yes")

    # ---------------------------------------------------------------- conversion

    def _contents(self, messages: list[dict[str, Any]]) -> tuple[str | None, list[Any]]:
        t = self.types
        system: list[str] = []
        contents: list[Any] = []
        pending_tool_parts: list[Any] = []

        def flush() -> None:
            if pending_tool_parts:
                contents.append(t.Content(role="user", parts=list(pending_tool_parts)))
                pending_tool_parts.clear()

        for m in messages:
            role = m["role"]
            if role == "tool":
                try:
                    payload = json.loads(m["content"])
                except (TypeError, json.JSONDecodeError):
                    payload = {"output": m["content"]}
                pending_tool_parts.append(t.Part.from_function_response(
                    name=m["name"], response=payload if isinstance(payload, dict) else {"output": payload},
                    id=None if m["tool_call_id"].startswith("gen_") else m["tool_call_id"]))
                continue
            flush()
            if role == "system":
                system.append(m["content"])
            elif role == "user":
                contents.append(t.Content(role="user", parts=[t.Part.from_text(text=m["content"])]))
            elif role == "assistant":
                if m.get("native") is not None:
                    contents.append(m["native"])  # keeps function calls + thought signatures intact
                elif m.get("content"):
                    contents.append(t.Content(role="model", parts=[t.Part.from_text(text=m["content"])]))
        flush()
        return ("\n\n".join(system) or None), contents

    def serialize_message(self, message: dict[str, Any]) -> str:
        native = message.get("native")
        if native is None:
            return json.dumps(message, default=str)
        # keep Gemini's own Content (function calls + thought signatures) exactly as returned
        return json.dumps({**message, "native": None, "native_json": native.model_dump_json(exclude_none=True)})

    def deserialize_message(self, data: str) -> dict[str, Any]:
        m = json.loads(data)
        if m.get("native_json"):
            m["native"] = self.types.Content.model_validate_json(m.pop("native_json"))
        return m

    def _flatten(self, contents: list[Any]) -> list[Any]:
        """Fallback: express function calls/responses as plain text (for calls made without tool declarations)."""
        t = self.types
        out = []
        for c in contents:
            parts = []
            for p in c.parts or []:
                if p.function_call:
                    parts.append(t.Part.from_text(text=f"[called tool {p.function_call.name} with {json.dumps(p.function_call.args)}]"))
                elif p.function_response:
                    parts.append(t.Part.from_text(text=f"[tool {p.function_response.name} result] {json.dumps(p.function_response.response, default=str)}"))
                elif p.text and not getattr(p, "thought", False):
                    parts.append(t.Part.from_text(text=p.text))
            if parts:
                out.append(t.Content(role=c.role, parts=parts))
        return out

    # ---------------------------------------------------------------- calls

    def _config(self, system: str | None, tools: list[ToolDefinition] | None, schema: dict[str, Any] | None,
                mode: str | None) -> Any:
        t = self.types
        kwargs: dict[str, Any] = {"system_instruction": system, "temperature": self.temperature,
                                  "automatic_function_calling": t.AutomaticFunctionCallingConfig(disable=True)}
        if tools:
            kwargs["tools"] = [t.Tool(function_declarations=[
                t.FunctionDeclaration(name=d.name, description=d.description, parameters_json_schema=d.parameters) for d in tools])]
            kwargs["tool_config"] = t.ToolConfig(function_calling_config=t.FunctionCallingConfig(mode=mode or "VALIDATED"))
        if schema is not None:
            kwargs["response_mime_type"] = "application/json"
            kwargs["response_json_schema"] = schema
        if self.thinking_budget is not None:
            kwargs["thinking_config"] = t.ThinkingConfig(thinking_budget=self.thinking_budget)
        return t.GenerateContentConfig(**kwargs)

    def _generate(self, contents: list[Any], config: Any) -> Any:
        from google.genai import errors

        try:
            return self.client.models.generate_content(model=self.model, contents=contents, config=config)
        except errors.APIError as exc:
            raise _GeminiCallError(exc) from exc

    def complete(self, messages, tools, response_schema, tool_choice) -> LLMTurn:
        started = time.perf_counter()
        system, contents = self._contents(messages)
        schema = inline_refs(response_schema)
        usage = [0, 0]
        try:
            if tool_choice == "none":
                resp = self._final_call(system, contents, schema)
            else:
                resp = self._tool_phase(system, contents, tools, schema)
                if not resp.function_calls and self._combined is False and _is_plain_answer(resp):
                    _add_usage(usage, resp)
                    follow = contents + [resp.candidates[0].content,
                                         self.types.Content(role="user", parts=[self.types.Part.from_text(text=FINALIZE_INSTRUCTION)])]
                    resp = self._final_call(system, follow, schema)
        except _GeminiCallError as exc:
            raise LLMProviderError(exc.user_message()) from exc
        _add_usage(usage, resp)
        return self._to_turn(resp, usage, int((time.perf_counter() - started) * 1000))

    def _tool_phase(self, system, contents, tools, schema) -> Any:
        if self._combined is not False:
            try:
                resp = self._generate(contents, self._config(system, tools, schema, "VALIDATED"))
                self._combined = True
                return resp
            except _GeminiCallError as exc:
                if self._combined is True or not exc.is_client_error:
                    raise
                log.info("Model %s rejected tools + response schema in one call (%s); using two-phase finalisation.",
                         self.model, exc.original)
                self._combined = False
        return self._generate(contents, self._config(system, tools, None, "VALIDATED"))

    def _final_call(self, system, contents, schema) -> Any:
        try:
            return self._generate(contents, self._config(system, None, schema, None))
        except _GeminiCallError as exc:
            if not exc.is_client_error:
                raise
            return self._generate(self._flatten(contents), self._config(system, None, schema, None))

    def _to_turn(self, resp: Any, usage: list[int], duration_ms: int) -> LLMTurn:
        feedback = getattr(resp, "prompt_feedback", None)
        if not resp.candidates:
            reason = getattr(feedback, "block_reason", None)
            return LLMTurn(tool_calls=[], content=None, refusal=f"Prompt blocked: {reason}" if reason else "Empty response",
                           finish_reason="blocked", assistant_message={"role": "assistant", "content": None, "native": None},
                           prompt_tokens=usage[0], completion_tokens=usage[1], duration_ms=duration_ms, raw=resp)
        cand = resp.candidates[0]
        raw_finish = getattr(cand.finish_reason, "value", cand.finish_reason) or ""
        finish = _FINISH_MAP.get(str(raw_finish), str(raw_finish).lower() or None)
        calls = [ToolCallRequest(id=fc.id or f"gen_{i}_{fc.name}", name=fc.name or "", arguments=json.dumps(fc.args or {}))
                 for i, fc in enumerate(resp.function_calls or [])]
        text = None
        if not calls and cand.content and cand.content.parts:
            text = "".join(p.text for p in cand.content.parts if p.text and not getattr(p, "thought", False)) or None
        if calls:
            finish = "tool_calls"
        refusal = f"Response blocked ({raw_finish})" if finish == "blocked" else None
        return LLMTurn(tool_calls=calls, content=text, refusal=refusal, finish_reason=finish,
                       assistant_message={"role": "assistant", "content": text, "native": cand.content},
                       prompt_tokens=usage[0], completion_tokens=usage[1], duration_ms=duration_ms, raw=resp)


class _GeminiCallError(Exception):
    def __init__(self, original: Exception):
        super().__init__(str(original))
        self.original = original
        code = getattr(original, "code", None)
        self.code = code
        self.is_client_error = isinstance(code, int) and 400 <= code < 500 and code not in (401, 403, 404, 429)

    def user_message(self) -> str:
        """Short, user-facing description (the raw API payload is logged, not shown)."""
        log.warning("Gemini API error: %s", self.original)
        detail = (getattr(self.original, "message", None) or str(self.original)).split("\n")[0].strip()
        if len(detail) > 220:
            detail = detail[:217] + "..."
        hints = {
            429: "Gemini rate limit or quota reached. Wait about a minute and try again, or check your plan's limits.",
            503: "The Gemini model is temporarily overloaded. Try again shortly, or set GEMINI_MODEL to a less busy model.",
            504: "The Gemini request timed out. Try again, or use a faster model.",
            404: "The configured GEMINI_MODEL is not available for this API key.",
            401: "The GEMINI_API_KEY was rejected.",
            403: "The GEMINI_API_KEY is not allowed to use this model.",
        }
        head = hints.get(self.code, "The Gemini API returned an error.")
        return f"{head} (HTTP {self.code}: {detail})" if self.code else f"{head} ({detail})"


def _is_plain_answer(resp: Any) -> bool:
    return bool(resp.candidates) and bool(resp.candidates[0].content and resp.candidates[0].content.parts)


def _add_usage(acc: list[int], resp: Any) -> None:
    u = getattr(resp, "usage_metadata", None)
    if u:
        acc[0] += u.prompt_token_count or 0
        acc[1] += (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)


def get_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider.lower() == "gemini":
        return GeminiProvider(settings)
    raise LLMProviderError(f"Unsupported LLM_PROVIDER '{settings.llm_provider}' (supported: gemini)")
