# Personal Expense Detective

An AI expense-analysis agent. Upload bank or credit-card CSVs, explore a dashboard, and ask questions in plain
language. A tool-calling agent investigates step by step and answers with evidence and charts.

- **Backend:** Python 3.11+, FastAPI, Pandas/NumPy, Pydantic v2, SQLite, Google Gemini (google-genai: schema-validated function calling + JSON-Schema structured output)
- **Frontend:** React + TypeScript, Vite, Tailwind CSS v4, Recharts, Lucide icons

```
backend/
  app/
    main.py              FastAPI routes
    config.py            env-based settings (.env)
    db.py                SQLite: transactions, uploads, conversations, agent/LLM/tool execution logs
    ingestion.py         CSV parsing, column mapping, date detection, validation, dedupe
    classification.py    income / refund / transfer / expense classification, category inference
    data_store.py        cached typed DataFrame + filters
    dashboard.py         dashboard built from the same tools the agent uses
    schemas.py           all Pydantic models (envelopes, FinalResponse, charts, API)
    tools/base.py        registry, strict JSON-Schema generator, validated executor (timeouts)
    tools/analytics.py   tools 1-9, 11, 12
    tools/charts.py      tool 10: generate_chart
    agent/engine.py      iterative agent loop
    agent/llm_provider.py pluggable provider (Gemini implemented)
    agent/prompts.py     system prompt
  tests/                 ingestion, tools, agent-loop tests (scripted fake LLM, no network)
  scripts/export_llm_log.py  export a conversation's full LLM interaction to Markdown
frontend/src/            App, Upload, Dashboard, Chat, generic ChartRenderer
sample_data/             template + generated demo data + alternative-format bank export
llm_logs/                recorded example conversations (queries, LLM responses, tool calls, tool results)
```

## How the agent works (the short version)

An LLM can't reliably add up 200 transactions, compute an 82% change or run outlier statistics. It would guess. So
every number comes from a Python tool, and the LLM only decides **which tool to call next** and **explains the result**.

1. The user's question goes to Gemini with the tool declarations (name, description, strict JSON schema).
2. Gemini replies with a structured tool call: `function_call {id, name, args}`. Each call includes a `reason`,
   one sentence on why it is calling that tool.
3. The app validates the name and arguments, runs the Python function and sends the result back
   ([engine.py](backend/app/agent/engine.py), the `while` loop in `run()`; [base.py](backend/app/tools/base.py) `execute_tool`).
4. Repeat: Gemini sees every earlier call and result, and may call more tools or fix a failed call.
5. Gemini returns the final answer as schema-validated JSON (summary, insights with evidence, charts, tables).

Every LLM call carries **all past interaction** of the conversation, including earlier queries, LLM responses,
tool calls, tool results and final answers, so follow-up questions build on what was already found. The chat UI
shows the **reasoning chain** for each answer: every LLM decision, and every tool call with its reason, arguments
and result.

## Examples and LLM logs

Full logs of real runs (`gemini-3.5-flash-lite`) are in [`llm_logs/`](llm_logs/). Each log lists, in order, each
user query, each LLM response with its tool calls (arguments and reason), each tool result exactly as returned to
the model, and the final structured answer.

| # | Questions | Tools the agent used (in order) | Log |
|---|---|---|---|
| 1 | "How much did I spend on food in December?" then the follow-up "Which merchant made up most of that?" | Q1: `get_available_date_range` → `analyse_spending_by_category` → `generate_chart`. Q2: `find_top_merchants` → `generate_chart` | [01](llm_logs/01_food_spending_with_follow_up.md) |
| 2 | "Compare November and December" | `compare_periods` → `generate_chart` (category spending, red/green by change) → `generate_chart` (income vs expenses) | [02](llm_logs/02_compare_november_december.md) |
| 3 | "Identify unusual transactions" then "Why was the biggest one flagged?" | Q1: `detect_unusual_transactions`. Q2: **no tools**: answered from the earlier tool result carried in the history | [03](llm_logs/03_unusual_transactions_with_follow_up.md) |
| 4 | "Find recurring payments" then "How much am I spending on subscriptions per month?" | Q1: `detect_recurring_payments` → `generate_chart` (**failed**: wrong column, error named the valid columns) → `generate_chart` (fixed). Q2: `detect_recurring_payments` → `generate_chart` → `search_transactions` → `generate_chart` | [04](llm_logs/04_recurring_payments_and_subscriptions.md) |

Example 4 shows the error handling: the tool returned `INVALID_CHART_CONFIG` with the message *"Series data_key
'estimated_monthly_cost' is not a column of dataset_001: ['merchant', 'frequency', …, 'monthly_cost', …]"*, and the
model's next call gave the reason *"Visualize recurring payments by monthly cost using correct column name"*.

To record your own log, ask questions in the chat, then run (from `backend/`):

```powershell
.venv\Scripts\python scripts\export_llm_log.py --latest ..\llm_logs\05_my_example.md "Example 5: my question"
```

## Setup

### 1. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
# edit .env: set GEMINI_API_KEY (and optionally GEMINI_MODEL)
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Vite proxies `/api` to the backend. The API key stays in the backend and is never sent to the browser.

### 3. Demo data

`sample_data/sample_transactions.csv` holds about 200 transactions from Sep to Dec 2026, covering salary, rent,
subscriptions, refunds, transfers and outliers. `sample_data/alt_format_bank_export.csv` shows column mapping:
it has different headers, DD/MM/YYYY dates, separate withdrawal and deposit columns, and no categories.
Regenerate both with `python sample_data/generate_sample.py`.

### Tests

```powershell
cd backend
.venv\Scripts\python -m pytest -q
```

## Configuration (`backend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | — | Required for the chat agent (`GOOGLE_API_KEY` also accepted). Get one at https://aistudio.google.com/apikey |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Any Gemini model with function calling and JSON-schema output |
| `GEMINI_STRUCTURED_WITH_TOOLS` | `auto` | Whether tools and the response schema go in one call (see below) |
| `GEMINI_THINKING_BUDGET` | model default | Optional thinking-token budget for thinking models |
| `AGENT_MAX_ITERATIONS` | 8 | Maximum LLM calls per question |
| `AGENT_MAX_TOOL_CALLS` | 12 | Maximum tool executions per question |
| `AGENT_TOOL_TIMEOUT_SECONDS` | 15 | Per-tool timeout |
| `AGENT_MAX_FORMAT_RETRIES` | 2 | Retries when the final JSON fails validation |
| `LLM_MAX_API_RETRIES` | 2 | SDK retries for transient API errors |
| `AGENT_HISTORY_TURNS` | 6 | Previous Q&A turns sent as follow-up context |
| `CURRENCY` | `INR` | Display and metadata currency |

## CSV format

Each row needs a date, a description, and **one amount: in the `debit` column (money out) or the `credit` column
(money in)**. No running balance is needed. Category, merchant and account are optional; a missing category is
inferred from the description.

```csv
date,description,debit,credit,category,merchant,account
2026-12-01,Swiggy Order,450,,Food,Swiggy,HDFC
2026-12-02,Salary Credit,,85000,Salary,Employer,HDFC
2026-12-03,Electricity Bill,2200,,Utilities,KSEB,HDFC
```

Download this template from the Upload page (**Sample template**). Bank exports with other headers are mapped
automatically, e.g. `Withdrawal Amt` / `Deposit Amt` (see `sample_data/alt_format_bank_export.csv`), and you can
adjust the mapping in the preview. A single `amount` column with a `type` column (DEBIT/CREDIT), or a signed
amount, is also accepted. Dates may be YYYY-MM-DD, DD/MM/YYYY and other common formats.

## Data conventions

**Sign convention.** `amount` is always stored as a **positive** number, rounded half-up to **2 decimal places**.
The direction is stored as `type` (`DEBIT` = money out, `CREDIT` = money in), taken from whether the amount was in
the debit or credit column. A derived
`signed_amount` is `+amount` for credits and `−amount` for debits. If a file has no type column, the sign of the
amount decides the type (negative means DEBIT), and the preview shows a warning.

**Flow classification** (`classification.py`):

| Type | Class | Counted as |
|---|---|---|
| CREDIT | `income` (salary, interest, dividend, ... by category or description) | Income |
| CREDIT | `refund` (refund, reversal, cashback) | Refund: **not income**, shown separately |
| CREDIT | `transfer_in` (self or internal transfer) | Excluded |
| CREDIT | `other_credit` (anything not classified) | **Not income**, shown separately |
| DEBIT | `transfer_out` (self transfer, credit-card bill payment) | Excluded (avoids double counting) |
| DEBIT | `expense` | Expenditure |

Net cash flow = income + refunds + other credits − expenditure. Internal transfers are left out.

**Duplicates.** Rows that have a `transaction_id` are fingerprinted by account and ID. Rows without one are
fingerprinted by date, description, amount, type and account, plus an occurrence index. This means two identical
coffees on the same day both count, but uploading the same statement twice adds nothing. Duplicates are checked
against stored data and across all files in one upload.

## Structured agent architecture

```
user question
   │
   ▼
AgentEngine ──► Gemini (function declarations, mode=VALIDATED + response_json_schema(FinalResponse))
   ▲              │
   │      message.tool_calls?  ── yes ─► validate name ∈ REGISTRY ─► validate args (Pydantic)
   │              │                       ─► run in thread with timeout ─► validate output model
   │              │                       ─► ToolResponse envelope {status, tool_name, execution_id, data, metadata, error}
   │              │                       ─► append as role=tool message ─┐
   │              no                                                       │
   │              ▼                                                        │
   │      FinalResponse.model_validate_json(content)                       │
   │        ├─ ok → status → AgentDecision (final / clarification / unable)│
   │        └─ invalid → controlled retry with validation errors           │
   └───────────────────────────────────────────────────────────────────────┘
```

- **Decisions come from structured fields only:** function calls, text, block reason and `finish_reason`, plus
  Pydantic validation. Free text is never searched for keywords. Decision types (`AgentDecision` enum) are
  `tool_call`, `final_response`, `clarification`, `unable_to_answer`, `tool_failure`, `malformed_response`,
  `refusal` and `limit_reached`.
- **Tool definitions** come from Pydantic argument models and are converted to a strict JSON Schema: every
  property is required, optional values are nullable, and `additionalProperties: false`. They are sent to Gemini
  as `parameters_json_schema`. Calls use function-calling mode `VALIDATED`, so Gemini constrains arguments to the
  schema (its counterpart of strict mode). The executor then validates them again with Pydantic. See the
  definitions at `GET /api/tools`.
- **Final response** uses `response_mime_type="application/json"` with `response_json_schema` = the
  `FinalResponse` schema (`$ref`s inlined). Some Gemini models can't take tools and a response schema in the same
  call. With `GEMINI_STRUCTURED_WITH_TOOLS=auto`, the provider tries both together first. If the API rejects
  that, it switches to two phases: tool calls without the schema, then a tool-free call that produces the
  schema-constrained JSON. The engine sees the same behaviour either way.
- **No arbitrary code.** Only functions in the registry can run. Model output is never evaluated as Python, SQL
  or JavaScript.
- **Errors are data.** Unknown tools, bad arguments, invalid date ranges, timeouts, output-validation failures
  and budget limits all return the error envelope, so the model can recover.
- **Limits.** When the tool budget is used up or the last iteration is reached, the engine calls the LLM with
  function calling turned off (tool-free, schema-only call) to force a final answer from the evidence gathered so far. If no valid answer arrives,
  the engine writes its own `partial` or `unable_to_answer` response with no invented numbers.
- **Charts can't be invented.** Each analytical tool registers its tabular results as `Dataset`s
  (`dataset_001`, ...) and lists them in `metadata.datasets`. `generate_chart` accepts only a `dataset_ref` and
  column names. It checks that the dataset exists, that the columns exist and are numeric, and that pie/donut
  values are valid. It returns a `ChartSpec` with its own `chart_id`. The final response must reference that
  `chart_id`. The server then swaps in the validated spec and the real dataset, and drops unknown charts with a
  limitation note. The frontend renders from the spec only; no LLM JavaScript ever runs.
- **Chart colours.** The model never chooses colours. It chooses what they mean. With `color_mode: "categorical"`,
  each series gets a fixed colour from a colourblind-checked palette. For period comparisons the model picks
  `color_mode: "change_direction"`, names the column holding the change (`change_key`), and says whether an
  increase is `"bad"` (spending), `"good"` (income, savings, net cash flow), or `"per_row"` (mixed metrics; the
  `compare_periods` totals carry an `increase_is` column). The app then draws the earlier period in grey and
  colours each later bar green (favourable) or red (unfavourable). A text key ("▲ higher (worse)") goes with the
  colours, so the meaning never depends on colour alone.
- **Evidence grounding.** Each `insights[].evidence` item names a `source_tool` and a value. The server checks
  that value against the numbers that tool actually returned in this request and marks it `verified`
  (shield icon in the UI). If any value fails the check, a limitation is added.
- **Tables** in the final response point to a dataset and a subset of its columns. The rows come from the server.
- **Execution logs** live in SQLite tables `agent_runs`, `llm_calls` and `tool_executions` (`GET /api/logs/runs`).
  The chat UI also shows the full trace for every answer.

### Tools

| # | Name | Purpose |
|---|---|---|
| 1 | `get_transaction_summary` | Income, expenses, refunds, net cash flow, averages, counts, largest transactions |
| 2 | `analyse_spending_by_category` | Category totals, counts, % of expenditure and income; focus mode adds top merchants |
| 3 | `analyse_spending_trend` | Daily, weekly or monthly series with period-over-period change and trend direction |
| 4 | `compare_periods` | Two periods: differences, % change, category deltas, biggest increases and decreases |
| 5 | `find_top_merchants` | Ranked merchants with totals, counts, averages and share |
| 6 | `detect_unusual_transactions` | IQR fence, z-score and per-merchant deviation, with thresholds and severity (not fraud) |
| 7 | `detect_recurring_payments` | Interval regularity and amount similarity, giving frequency, monthly cost and confidence |
| 8 | `analyse_spending_by_day` | Weekday vs weekend (per calendar day) and day-of-week breakdown |
| 9 | `search_transactions` | Search by keyword, merchant, category, amount, date and type, sorted |
| 10 | `generate_chart` | Validated chart spec from an existing dataset |
| 11 | `get_available_categories` | Categories with counts and totals |
| 12 | `get_available_date_range` | Date span, months (complete or partial), accounts, suggested intervals |

## API

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | Status, model, whether an LLM key is set, transaction count |
| GET | `/api/upload/template` | Sample CSV |
| POST | `/api/upload/preview` | multipart `files[]` (+ optional `column_mapping` JSON), returns validation report and preview token |
| POST | `/api/upload/commit` | `{preview_token}`, appends new rows and skips duplicates |
| GET | `/api/uploads` | Upload history |
| GET/DELETE | `/api/transactions` | List or clear stored transactions |
| GET | `/api/dashboard` | Cards and chart specs/datasets; filters: `start_date`, `end_date`, `category`, `account`, `merchant`, `type` |
| POST | `/api/chat` | `{message, conversation_id?}`, returns `ChatResponse` (structured answer, charts, tables, trace) |
| GET | `/api/tools` | The exact strict tool definitions sent to the LLM |
| GET | `/api/logs/runs` | Recent agent runs with LLM-call and tool-execution logs |

## Notes and limitations

- Data is stored for a single user in a local SQLite database (`backend/data/`).
- Categories are inferred from keywords only when the CSV has none. Inferred categories are marked with `*` in
  the preview.
- Only the Gemini provider is implemented. To add another, subclass `LLMProvider` in `agent/llm_provider.py` and register it in `get_provider`.
- The agent gives observations based on your data. It is not a licensed financial adviser.

## Logs

Everything the backend does is written to **`backend/logs/`**, created on first start:

| File | What's in it |
|---|---|
| `app.log` | Readable log of the server: startup settings, every HTTP request with status and timing, uploads, each agent run with its model calls and tool calls, warnings and errors |
| `errors.log` | Warnings and errors only: failed requests, rejected uploads, tool errors, Gemini API problems, startup failures such as "address already in use" |
| `agent.jsonl` | One JSON object per line for each agent event (`run_started`, `llm_call`, `tool_execution`, `run_finished`), including tool arguments, token counts and timings. Easy to search, or load with `pandas.read_json("agent.jsonl", lines=True)` |

Each file rolls over at 5 MB and keeps 5 old copies (`app.log.1`, `app.log.2`, …). Change this with `LOG_DIR`,
`LOG_LEVEL`, `LOG_MAX_MB` and `LOG_BACKUP_COUNT` in `backend/.env`. API keys are never logged, and the folder is
git-ignored. The same agent data is also kept in the SQLite database and served at `/api/logs/runs`.

To follow the log live while the backend runs:

```powershell
Get-Content backend\logs\app.log -Wait -Tail 20
```

