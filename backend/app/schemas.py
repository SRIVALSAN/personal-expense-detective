"""Pydantic models shared across ingestion, tools, the agent engine and the API."""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# ============================================================ ingestion


class RowIssue(BaseModel):
    filename: str
    row_number: int
    severity: Literal["error", "warning"]
    message: str
    raw: dict[str, str] = {}


class FilePreview(BaseModel):
    filename: str
    total_rows: int
    detected_date_format: str | None
    column_mapping: dict[str, str]
    unmapped_columns: list[str]
    source_columns: list[str]
    missing_required_columns: list[str]
    missing_optional_columns: list[str] = []


class PreviewRow(BaseModel):
    row_number: int
    filename: str
    status: Literal["new", "duplicate_existing", "duplicate_in_batch"]
    transaction_id: str
    date: str
    description: str
    amount: float
    type: Literal["DEBIT", "CREDIT"]
    category: str
    category_inferred: bool
    account: str
    merchant: str
    balance: float | None
    flow_class: str


class PreviewResponse(BaseModel):
    preview_token: str
    files: list[FilePreview]
    total_rows: int
    valid_rows: int
    new_rows: int
    duplicate_rows: int
    invalid_rows: int
    errors: list[str]
    warnings: list[str]
    row_issues: list[RowIssue]
    preview_rows: list[PreviewRow]
    can_commit: bool


class CommitRequest(BaseModel):
    preview_token: str


class CommitResult(BaseModel):
    upload_id: str
    rows_inserted: int
    duplicates_skipped: int
    invalid_rows: int
    total_transactions: int


# ============================================================ datasets & charts


class ChartType(str, Enum):
    bar = "bar"
    line = "line"
    pie = "pie"
    donut = "donut"
    area = "area"
    scatter = "scatter"


class Dataset(BaseModel):
    """A validated, tabular analytical result. Charts and tables only ever reference these."""
    dataset_id: str
    source_tool: str
    description: str
    columns: list[str]
    rows: list[dict[str, Any]]
    column_labels: dict[str, str] = Field(default_factory=dict, description="Display headers for columns whose key is not self-explanatory")


class DatasetRef(BaseModel):
    dataset_id: str
    description: str
    columns: list[str]
    row_count: int


class SeriesSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    data_key: str
    color: str | None = None


class ChartSpec(BaseModel):
    """Chart configuration (no data) — rendered by the frontend with Recharts."""
    chart_id: str
    chart_type: ChartType
    title: str
    description: str
    dataset_ref: str
    x_axis: str
    y_axis: str | None
    series: list[SeriesSpec]
    stacked: bool = False
    unit: str | None = None
    # Semantic colouring chosen by the model; the app maps it to fixed status colours.
    color_mode: Literal["categorical", "change_direction"] = "categorical"
    change_key: str | None = None
    increase_is: Literal["good", "bad", "per_row"] | None = None
    baseline_series: str | None = None  # data_key drawn in neutral grey (the period being compared against)


class RenderableChart(BaseModel):
    spec: ChartSpec
    dataset: Dataset


# ============================================================ tool envelope


class ToolStatus(str, Enum):
    success = "success"
    error = "error"


class ToolErrorCode(str, Enum):
    UNKNOWN_TOOL = "UNKNOWN_TOOL"
    INVALID_ARGUMENTS = "INVALID_ARGUMENTS"
    INVALID_DATE_RANGE = "INVALID_DATE_RANGE"
    NO_DATA = "NO_DATA"
    DATASET_NOT_FOUND = "DATASET_NOT_FOUND"
    INVALID_CHART_CONFIG = "INVALID_CHART_CONFIG"
    TIMEOUT = "TIMEOUT"
    OUTPUT_VALIDATION_FAILED = "OUTPUT_VALIDATION_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    LIMIT_EXCEEDED = "LIMIT_EXCEEDED"


class ToolError(BaseModel):
    code: ToolErrorCode
    message: str


class ToolResponse(BaseModel):
    status: ToolStatus
    tool_name: str
    execution_id: str
    data: dict[str, Any] | None
    metadata: dict[str, Any]
    error: ToolError | None


# ============================================================ structured final response (LLM output)


class ResponseStatus(str, Enum):
    completed = "completed"
    needs_clarification = "needs_clarification"
    unable_to_answer = "unable_to_answer"
    partial = "partial"


class ResponseType(str, Enum):
    analysis = "analysis"
    summary = "summary"
    comparison = "comparison"
    list = "list"
    clarification = "clarification"
    error = "error"


class Severity(str, Enum):
    info = "info"
    low = "low"
    medium = "medium"
    high = "high"


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric: str = Field(description="Name of the metric, e.g. 'Food expenditure in December'")
    value: float = Field(description="Exact numeric value copied from a tool result. Never estimate.")
    unit: str | None = Field(description="Unit such as INR, %, transactions, days; null if unitless")
    source_tool: str = Field(description="Name of the tool whose result contains this value")


class Insight(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    description: str
    severity: Severity
    evidence: list[Evidence]


class SeriesRef(BaseModel):
    """Series as the model refers to it in the final response (colours are assigned by the app, not the model)."""
    model_config = ConfigDict(extra="forbid")
    name: str
    data_key: str


class ChartReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chart_id: str = Field(description="chart_id returned by generate_chart")
    chart_type: ChartType
    title: str
    description: str
    dataset_ref: str
    x_axis: str
    y_axis: str | None
    series: list[SeriesRef]


class TableReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    table_id: str
    title: str
    dataset_ref: str = Field(description="dataset_id from a tool result's metadata.datasets")
    columns: list[str] = Field(description="Subset of that dataset's columns to display, in order")
    max_rows: int | None = Field(description="Maximum rows to show; null for the default (25)")


class FinalResponse(BaseModel):
    """The ONLY shape the model may use to finish a turn."""
    model_config = ConfigDict(extra="forbid")
    status: ResponseStatus
    response_type: ResponseType
    summary: str = Field(description="One to three sentence direct answer to the user's question")
    insights: list[Insight]
    charts: list[ChartReference]
    tables: list[TableReference]
    follow_up_questions: list[str]
    limitations: list[str]
    clarification_question: str | None = Field(description="Set only when status is needs_clarification")


# ============================================================ agent / API


class AgentDecision(str, Enum):
    """What the agent engine concluded from one LLM turn (derived from structured API fields)."""
    tool_call = "tool_call"
    final_response = "final_response"
    clarification = "clarification"
    unable_to_answer = "unable_to_answer"
    tool_failure = "tool_failure"
    malformed_response = "malformed_response"
    refusal = "refusal"
    limit_reached = "limit_reached"


class TraceStep(BaseModel):
    step: int
    iteration: int
    kind: Literal["llm", "tool"]
    decision: AgentDecision | None = None
    tool_name: str | None = None
    execution_id: str | None = None
    arguments: dict[str, Any] | None = None
    status: str | None = None
    error: ToolError | None = None
    duration_ms: int
    summary: str | None = None
    reason: str | None = None        # tool steps: the model's stated reason for calling the tool
    result: Any | None = None        # tool steps: the data the tool returned (long lists shortened for display)


class ResolvedEvidence(Evidence):
    model_config = ConfigDict(extra="ignore")
    verified: bool = Field(description="True when the value was found in this request's tool outputs")


class ResolvedInsight(BaseModel):
    title: str
    description: str
    severity: Severity
    evidence: list[ResolvedEvidence]


class ResolvedTable(BaseModel):
    table_id: str
    title: str
    columns: list[str]
    column_labels: dict[str, str] = {}
    rows: list[dict[str, Any]]
    total_rows: int


class ChatResponse(BaseModel):
    conversation_id: str
    run_id: str
    status: ResponseStatus
    response_type: ResponseType
    summary: str
    insights: list[ResolvedInsight]
    charts: list[RenderableChart]
    tables: list[ResolvedTable]
    follow_up_questions: list[str]
    limitations: list[str]
    clarification_question: str | None
    trace: list[TraceStep]
    iterations: int
    tool_calls: int
    duration_ms: int
    model: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None
