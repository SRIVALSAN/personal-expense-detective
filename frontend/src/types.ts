// Mirrors backend/app/schemas.py — the frontend renders only these structured fields.

export type ChartType = "bar" | "line" | "pie" | "donut" | "area" | "scatter";
export type Severity = "info" | "low" | "medium" | "high";
export type ResponseStatus = "completed" | "needs_clarification" | "unable_to_answer" | "partial";

export interface Dataset {
  dataset_id: string;
  source_tool: string;
  description: string;
  columns: string[];
  rows: Record<string, string | number | boolean | null>[];
  column_labels: Record<string, string>;
}

export interface SeriesSpec {
  name: string;
  data_key: string;
  color: string | null;
}

export interface ChartSpec {
  chart_id: string;
  chart_type: ChartType;
  title: string;
  description: string;
  dataset_ref: string;
  x_axis: string;
  y_axis: string | null;
  series: SeriesSpec[];
  stacked: boolean;
  unit: string | null;
  color_mode: "categorical" | "change_direction";
  change_key: string | null;
  increase_is: "good" | "bad" | "per_row" | null;
  baseline_series: string | null;
}

export interface RenderableChart {
  spec: ChartSpec;
  dataset: Dataset;
}

export interface FilePreview {
  filename: string;
  total_rows: number;
  detected_date_format: string | null;
  column_mapping: Record<string, string>;
  unmapped_columns: string[];
  source_columns: string[];
  missing_required_columns: string[];
  missing_optional_columns: string[];
}

export interface RowIssue {
  filename: string;
  row_number: number;
  severity: "error" | "warning";
  message: string;
}

export interface PreviewRow {
  row_number: number;
  filename: string;
  status: "new" | "duplicate_existing" | "duplicate_in_batch";
  transaction_id: string;
  date: string;
  description: string;
  amount: number;
  type: "DEBIT" | "CREDIT";
  category: string;
  category_inferred: boolean;
  account: string;
  merchant: string;
  balance: number | null;
  flow_class: string;
}

export interface PreviewResponse {
  preview_token: string;
  files: FilePreview[];
  total_rows: number;
  valid_rows: number;
  new_rows: number;
  duplicate_rows: number;
  invalid_rows: number;
  errors: string[];
  warnings: string[];
  row_issues: RowIssue[];
  preview_rows: PreviewRow[];
  can_commit: boolean;
}

export interface CommitResult {
  upload_id: string;
  rows_inserted: number;
  duplicates_skipped: number;
  invalid_rows: number;
  total_transactions: number;
}

export interface SummaryCards {
  total_income: number;
  total_expenditure: number;
  total_refunds: number;
  net_cash_flow: number;
  average_daily_expenditure: number;
  largest_transaction_amount: number | null;
  largest_transaction_label: string | null;
  total_transactions: number;
  date_start: string | null;
  date_end: string | null;
}

export interface DashboardResponse {
  has_data: boolean;
  currency: string;
  cards: SummaryCards | null;
  charts: RenderableChart[];
  options: { min_date: string | null; max_date: string | null; categories: string[]; accounts: string[]; merchants: string[] };
  filtered_count: number;
}

export interface Evidence {
  metric: string;
  value: number;
  unit: string | null;
  source_tool: string;
  verified: boolean;
}

export interface Insight {
  title: string;
  description: string;
  severity: Severity;
  evidence: Evidence[];
}

export interface ResolvedTable {
  table_id: string;
  title: string;
  columns: string[];
  column_labels: Record<string, string>;
  rows: Record<string, unknown>[];
  total_rows: number;
}

export interface TraceStep {
  step: number;
  iteration: number;
  kind: "llm" | "tool";
  decision: string | null;
  tool_name: string | null;
  execution_id: string | null;
  arguments: Record<string, unknown> | null;
  status: string | null;
  error: { code: string; message: string } | null;
  duration_ms: number;
  summary: string | null;
  reason: string | null;
  result: unknown;
}

export interface ChatResponse {
  conversation_id: string;
  run_id: string;
  status: ResponseStatus;
  response_type: string;
  summary: string;
  insights: Insight[];
  charts: RenderableChart[];
  tables: ResolvedTable[];
  follow_up_questions: string[];
  limitations: string[];
  clarification_question: string | null;
  trace: TraceStep[];
  iterations: number;
  tool_calls: number;
  duration_ms: number;
  model: string;
}

export interface Health {
  status: string;
  llm_configured: boolean;
  llm_key_env: string;
  model: string;
  currency: string;
  transaction_count: number;
}
