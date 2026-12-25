"""Tool registry, strict JSON-Schema generation, execution context and the validated executor."""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable

import pandas as pd
import typing

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from ..schemas import Dataset, DatasetRef, ChartSpec, ToolError, ToolErrorCode, ToolResponse, ToolStatus

# --------------------------------------------------------------- strict JSON schema

_DROP_KEYWORDS = {"title", "default", "examples", "format", "minLength", "maxLength", "minimum", "maximum",
                  "exclusiveMinimum", "exclusiveMaximum", "minItems", "maxItems", "pattern", "uniqueItems"}


def _strictify(node: Any) -> Any:
    if isinstance(node, list):
        return [_strictify(n) for n in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:  # strict mode: no sibling keywords next to $ref
        return {"$ref": node["$ref"]}
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in _DROP_KEYWORDS:
            continue
        if key in ("properties", "$defs"):
            out[key] = {name: _strictify(sub) for name, sub in value.items()}
        elif key == "const":
            out["enum"] = [value]
        else:
            out[key] = _strictify(value)
    if out.get("type") == "object" or "properties" in out:
        out["type"] = "object"
        out.setdefault("properties", {})
        out["required"] = list(out["properties"].keys())  # strict: every property required (nullable instead)
        out["additionalProperties"] = False
    return out


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Convert a Pydantic model into an OpenAI strict-mode compatible JSON Schema."""
    return _strictify(model.model_json_schema())


# --------------------------------------------------------------- argument base model

_NULL_STRINGS = {"null", "none", "nil", "undefined", ""}


class StrictArgs(BaseModel):
    """Base for every tool-argument model: unknown keys are rejected.

    Some models emit the *string* "null" for an optional field instead of JSON null. For fields that accept None,
    such placeholder strings are normalised to None before validation so they are not treated as real filters.
    """
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _null_strings_to_none(cls, data: typing.Any) -> typing.Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        for name, field in cls.model_fields.items():
            v = out.get(name)
            if isinstance(v, str) and v.strip().lower() in _NULL_STRINGS and type(None) in typing.get_args(field.annotation):
                out[name] = None
        return out


# --------------------------------------------------------------- context


class ToolExecutionError(Exception):
    def __init__(self, code: ToolErrorCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ToolContext:
    """Per-request state shared by tools: data, produced datasets and validated charts."""
    df: pd.DataFrame
    currency: str
    run_id: str
    datasets: dict[str, Dataset] = field(default_factory=dict)
    charts: dict[str, ChartSpec] = field(default_factory=dict)
    tool_outputs: list[ToolResponse] = field(default_factory=list)
    _exec_counter: int = 0
    _dataset_counter: int = 0
    _chart_counter: int = 0

    def next_execution_id(self) -> str:
        self._exec_counter += 1
        return f"EXP-{self._exec_counter:03d}"

    def add_dataset(self, source_tool: str, description: str, rows: list[dict[str, Any]], columns: list[str] | None = None,
                    column_labels: dict[str, str] | None = None) -> Dataset:
        self._dataset_counter += 1
        cols = columns or (list(rows[0].keys()) if rows else [])
        ds = Dataset(dataset_id=f"dataset_{self._dataset_counter:03d}", source_tool=source_tool, description=description,
                     columns=cols, rows=rows, column_labels=column_labels or {})
        self.datasets[ds.dataset_id] = ds
        return ds

    def next_chart_id(self) -> str:
        self._chart_counter += 1
        return f"chart_{self._chart_counter:03d}"

    # ---- shared validation helpers used by many tools

    def require_data(self) -> pd.DataFrame:
        if self.df.empty:
            raise ToolExecutionError(ToolErrorCode.NO_DATA, "No transactions have been uploaded yet.")
        return self.df

    @property
    def data_start(self) -> date:
        return self.df["date"].min().date()

    @property
    def data_end(self) -> date:
        return self.df["date"].max().date()

    def resolve_range(self, start: str | None, end: str | None) -> tuple[pd.Timestamp, pd.Timestamp, list[str]]:
        """Validate an optional date range against the available data. Returns (start, end, notes)."""
        self.require_data()
        notes: list[str] = []
        try:
            s = pd.Timestamp(date.fromisoformat(start)) if start else pd.Timestamp(self.data_start)
            e = pd.Timestamp(date.fromisoformat(end)) if end else pd.Timestamp(self.data_end)
        except ValueError as exc:
            raise ToolExecutionError(ToolErrorCode.INVALID_ARGUMENTS, f"Dates must be YYYY-MM-DD ({exc}).") from exc
        if s > e:
            raise ToolExecutionError(ToolErrorCode.INVALID_DATE_RANGE, f"start_date {s.date()} is after end_date {e.date()}.")
        ds, de = pd.Timestamp(self.data_start), pd.Timestamp(self.data_end)
        if e < ds or s > de:
            raise ToolExecutionError(
                ToolErrorCode.INVALID_DATE_RANGE,
                f"The requested range {s.date()}..{e.date()} is outside the available data ({ds.date()}..{de.date()}).",
            )
        if s < ds or e > de:
            notes.append(f"Requested range partially outside available data ({ds.date()}..{de.date()}); only overlapping dates analysed.")
        return s, e, notes


@dataclass
class ToolResult:
    data: BaseModel
    records_analysed: int
    datasets: list[Dataset] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class ToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    output_model: type[BaseModel]
    func: Callable[[Any, ToolContext], ToolResult]

    def definition(self) -> dict[str, Any]:
        """Provider-neutral tool definition: name, description and a strict JSON Schema for the arguments.

        Every tool also takes a required `reason`: one sentence from the model on why it is calling the tool.
        It is shown in the reasoning chain and removed before the tool function runs.
        """
        params = strict_schema(self.args_model)
        params["properties"] = {"reason": REASON_SCHEMA, **params["properties"]}
        params["required"] = ["reason", *params["required"]]
        return {"name": self.name, "description": self.description, "parameters": params}


REASON_SCHEMA = {"type": "string",
                 "description": "One short sentence: why you are calling this tool now and what you expect to learn."}

REGISTRY: dict[str, ToolSpec] = {}


def register(name: str, description: str, args_model: type[BaseModel], output_model: type[BaseModel]):
    def deco(func: Callable[[Any, ToolContext], ToolResult]):
        if name in REGISTRY:
            raise RuntimeError(f"Duplicate tool name {name}")
        REGISTRY[name] = ToolSpec(name, description, args_model, output_model, func)
        return func
    return deco


# --------------------------------------------------------------- executor

_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="tool")


def _error(name: str, exec_id: str, code: ToolErrorCode, message: str) -> ToolResponse:
    return ToolResponse(status=ToolStatus.error, tool_name=name, execution_id=exec_id, data=None, metadata={},
                        error=ToolError(code=code, message=message))


def execute_tool(name: str, raw_arguments: str | dict[str, Any], ctx: ToolContext, timeout_s: float) -> tuple[ToolResponse, dict[str, Any] | None]:
    """Validate the tool name and arguments, execute with a timeout, validate the output, wrap in the envelope.

    Only functions present in REGISTRY can ever run — model output is never evaluated as code.
    Returns (envelope, parsed_arguments_or_None).
    """
    exec_id = ctx.next_execution_id()
    spec = REGISTRY.get(name)
    if spec is None:
        resp = _error(name, exec_id, ToolErrorCode.UNKNOWN_TOOL, f"Tool '{name}' is not registered. Available: {', '.join(REGISTRY)}")
        ctx.tool_outputs.append(resp)
        return resp, None
    args_obj: Any = None
    try:
        args_obj = json.loads(raw_arguments) if isinstance(raw_arguments, str) else raw_arguments
        if isinstance(args_obj, dict):  # `reason` is for the reasoning chain, not the tool function
            args_obj = {k: v for k, v in args_obj.items() if k != "reason"}
        args = spec.args_model.model_validate(args_obj)
    except (json.JSONDecodeError, ValidationError, TypeError) as exc:
        msg = exc.errors(include_url=False, include_context=False) if isinstance(exc, ValidationError) else str(exc)
        resp = _error(name, exec_id, ToolErrorCode.INVALID_ARGUMENTS, f"Invalid arguments: {msg}")
        ctx.tool_outputs.append(resp)
        return resp, args_obj if isinstance(args_obj, dict) else None

    started = time.perf_counter()
    try:
        future = _pool.submit(spec.func, args, ctx)
        result: ToolResult = future.result(timeout=timeout_s)
        validated = spec.output_model.model_validate(result.data.model_dump(mode="json"))
    except FutureTimeout:
        resp = _error(name, exec_id, ToolErrorCode.TIMEOUT, f"Tool exceeded the {timeout_s:.0f}s execution timeout.")
    except ToolExecutionError as exc:
        resp = _error(name, exec_id, exc.code, exc.message)
    except ValidationError as exc:
        resp = _error(name, exec_id, ToolErrorCode.OUTPUT_VALIDATION_FAILED, f"Tool output failed schema validation: {exc.error_count()} error(s).")
    except Exception as exc:  # noqa: BLE001 — surface as a structured tool error, never crash the agent
        resp = _error(name, exec_id, ToolErrorCode.INTERNAL_ERROR, f"{type(exc).__name__}: {exc}")
    else:
        refs = [DatasetRef(dataset_id=d.dataset_id, description=d.description, columns=d.columns, row_count=len(d.rows)).model_dump()
                for d in result.datasets]
        metadata: dict[str, Any] = {
            "records_analysed": result.records_analysed,
            "currency": ctx.currency,
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "datasets": refs,
        }
        if result.notes:
            metadata["notes"] = result.notes
        resp = ToolResponse(status=ToolStatus.success, tool_name=name, execution_id=exec_id,
                            data=validated.model_dump(mode="json"), metadata=metadata, error=None)
    ctx.tool_outputs.append(resp)
    return resp, args.model_dump(mode="json")
