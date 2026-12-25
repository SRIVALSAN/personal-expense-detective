# Example 2: Compare November and December

- Conversation: `CONV-6568fbc4c3`
- Model: `gemini-3.5-flash-lite` (Google Gemini, native function calling, VALIDATED mode)
- Tools offered on every LLM call: 12 (`get_transaction_summary`, `analyse_spending_by_category`, `analyse_spending_trend`, `compare_periods`, `find_top_merchants`, `detect_unusual_transactions`, `detect_recurring_payments`, `analyse_spending_by_day`, `search_transactions`, `get_available_categories`, `get_available_date_range`, `generate_chart`)
- Every LLM call carries the system prompt, the tool declarations and **all past interaction** of the conversation: earlier queries, LLM responses, tool calls, tool results and final answers.

## Query 1: Compare November and December

Run `RUN-3ea0151757`: completed, 4 LLM calls, 3 tool calls, 17.5s

**User query:** Compare November and December

### LLM response 1 → tool call, 4636 prompt tokens, 4006 ms

- Tool: **`compare_periods`**  
  Reason: _Compare income and expenses between November and December 2026 to see how spending and earnings changed._

```json
{
  "period_1": {
    "end_date": "2026-11-30",
    "label": "November 2026",
    "start_date": "2026-11-01"
  },
  "period_2": {
    "start_date": "2026-12-01",
    "end_date": "2026-12-22",
    "label": "December 2026"
  },
  "category": null
}
```

#### Tool result: `compare_periods`

```json
{
  "status": "success",
  "tool_name": "compare_periods",
  "execution_id": "EXP-001",
  "data": {
    "period_1": {
      "label": "November 2026",
      "start_date": "2026-11-01",
      "end_date": "2026-11-30",
      "days": 30,
      "expenses": 90366.67,
      "income": 85000.0,
      "refunds": 0.0,
      "net_cash_flow": -5366.67,
      "expense_transactions": 45,
      "average_daily_expenditure": 3012.22
    },
    "period_2": {
      "label": "December 2026",
      "start_date": "2026-12-01",
      "end_date": "2026-12-22",
      "days": 22,
      "expenses": 164494.88,
      "income": 120000.0,
      "refunds": 1749.0,
      "net_cash_flow": -42745.88,
      "expense_transactions": 43,
      "average_daily_expenditure": 7477.04
    },
    "category": null,
    "expense_difference": 74128.21,
    "expense_change_pct": 82.03,
    "income_difference": 35000.0,
    "income_change_pct": 41.18,
    "category_comparison": [
      {
        "category": "Shopping",
        "period_1_amount": 17562.24,
        "period_2_amount": 79900.0,
        "difference": 62337.76,
        "change_pct": 354.95
      },
      {
        "category": "Food",
        "period_1_amount": 11236.35,
        "period_2_amount": 17229.43,
        "difference": 5993.08,
        "change_pct": 53.34
      },
      {
        "category": "Groceries",
        "period_1_amount": 12361.58,
        "period_2_amount": 16971.14,
        "difference": 4609.56,
        "change_pct": 37.29
      },
      {
        "category": "Cash Withdrawal",
        "period_1_amount": 0.0,
        "period_2_amount": 3000.0,
        "difference": 3000.0,
        "change_pct": null
      },
      {
        "category": "Entertainment",
        "period_1_amount": 2795.05,
        "period_2_amount": 0.0,
        "difference": -2795.05,
        "change_pct": -100.0
      },
      {
        "category": "Transport",
        "period_1_amount": 1692.37,
        "period_2_amount": 2360.06,
        "difference": 667.69,
        "change_pct": 39.45
      },
      {
        "category": "Utilities",
        "period_1_amount": 2821.08,
        "period_2_amount": 3136.25,
        "difference": 315.17,
        "change_pct": 11.17
      },
      {
        "category": "EMI & Loans",
        "period_1_amount": 12500.0,
        "period_2_amount": 12500.0,
        "difference": 0.0,
        "change_pct": 0.0
      },
      {
        "category": "Health",
        "period_1_amount": 1500.0,
        "period_2_amount": 1500.0,
        "difference": 0.0,
        "change_pct": 0.0
      },
      {
        "category": "Investments",
        "period_1_amount": 5000.0,
        "period_2_amount": 5000.0,
        "difference": 0.0,
        "change_pct": 0.0
      },
      {
        "category": "Rent",
        "period_1_amount": 22000.0,
        "period_2_amount": 22000.0,
        "difference": 0.0,
        "change_pct": 0.0
      },
      {
        "category": "Subscriptions",
        "period_1_amount": 898.0,
        "period_2_amount": 898.0,
        "difference": 0.0,
        "change_pct": 0.0
      }
    ],
    "biggest_increases": [
      {
        "category": "Shopping",
        "period_1_amount": 17562.24,
        "period_2_amount": 79900.0,
        "difference": 62337.76,
        "change_pct": 354.95
      },
      {
        "category": "Food",
        "period_1_amount": 11236.35,
        "period_2_amount": 17229.43,
        "difference": 5993.08,
        "change_pct": 53.34
      },
      {
        "category": "Groceries",
        "period_1_amount": 12361.58,
        "period_2_amount": 16971.14,
        "difference": 4609.56,
        "change_pct": 37.29
      }
    ],
    "biggest_decreases": [
      {
        "category": "Entertainment",
        "period_1_amount": 2795.05,
        "period_2_amount": 0.0,
        "difference": -2795.05,
        "change_pct": -100.0
      }
    ]
  },
  "metadata": {
    "records_analysed": 88,
    "currency": "INR",
    "duration_ms": 6,
    "datasets": [
      {
        "dataset_id": "dataset_001",
        "description": "Category expenditure: November 2026 vs December 2026 (period_1=November 2026, period_2=December 2026)",
        "columns": [
          "category",
          "period_1",
          "period_2",
          "difference"
        ],
        "row_count": 12
      },
      {
        "dataset_id": "dataset_002",
        "description": "Totals: November 2026 vs December 2026",
        "columns": [
          "metric",
          "period_1",
          "period_2",
          "difference",
          "increase_is"
        ],
        "row_count": 3
      }
    ]
  },
  "error": null
}
```

### LLM response 2 → tool call, 6045 prompt tokens, 3579 ms

- Tool: **`generate_chart`**  
  Reason: _Generate a chart showing the overall financial changes between November and December._

```json
{
  "title": "November vs December Financial Summary",
  "max_points": null,
  "description": "Comparison of income, expenses, and net cash flow between November and December 2026",
  "x_axis": "metric",
  "increase_is": "per_row",
  "sort": "none",
  "series": [
    {
      "name": "November 2026",
      "data_key": "period_1"
    },
    {
      "data_key": "period_2",
      "name": "December 2026"
    }
  ],
  "group_by": null,
  "color_mode": "change_direction",
  "change_key": "difference",
  "chart_type": "bar",
  "dataset_ref": "dataset_002",
  "y_axis": "INR",
  "stacked": false
}
```

#### Tool result: `generate_chart`

```json
{
  "status": "success",
  "tool_name": "generate_chart",
  "execution_id": "EXP-002",
  "data": {
    "chart": {
      "chart_id": "chart_001",
      "chart_type": "bar",
      "title": "November vs December Financial Summary",
      "description": "Comparison of income, expenses, and net cash flow between November and December 2026",
      "dataset_ref": "dataset_002",
      "x_axis": "metric",
      "y_axis": "INR",
      "series": [
        {
          "name": "November 2026",
          "data_key": "period_1",
          "color": "#9aa3ae"
        },
        {
          "name": "December 2026",
          "data_key": "period_2",
          "color": null
        }
      ],
      "stacked": false,
      "unit": "INR",
      "color_mode": "change_direction",
      "change_key": "difference",
      "increase_is": "per_row",
      "baseline_series": "period_1"
    },
    "points": 3,
    "dataset_ref": "dataset_002"
  },
  "metadata": {
    "records_analysed": 3,
    "currency": "INR",
    "duration_ms": 0,
    "datasets": []
  },
  "error": null
}
```

### LLM response 3 → tool call, 6491 prompt tokens, 3288 ms

- Tool: **`generate_chart`**  
  Reason: _Generate a chart comparing category spending between November and December._

```json
{
  "group_by": null,
  "x_axis": "category",
  "dataset_ref": "dataset_001",
  "max_points": 10,
  "chart_type": "bar",
  "stacked": false,
  "title": "Spending by Category: November vs December",
  "sort": "desc",
  "series": [
    {
      "name": "November",
      "data_key": "period_1"
    },
    {
      "name": "December",
      "data_key": "period_2"
    }
  ],
  "color_mode": "change_direction",
  "change_key": "difference",
  "description": "Category-level spending changes between November and December 2026",
  "increase_is": "bad",
  "y_axis": "INR"
}
```

#### Tool result: `generate_chart`

```json
{
  "status": "success",
  "tool_name": "generate_chart",
  "execution_id": "EXP-003",
  "data": {
    "chart": {
      "chart_id": "chart_002",
      "chart_type": "bar",
      "title": "Spending by Category: November vs December",
      "description": "Category-level spending changes between November and December 2026",
      "dataset_ref": "dataset_003",
      "x_axis": "category",
      "y_axis": "INR",
      "series": [
        {
          "name": "November",
          "data_key": "period_1",
          "color": "#9aa3ae"
        },
        {
          "name": "December",
          "data_key": "period_2",
          "color": null
        }
      ],
      "stacked": false,
      "unit": "INR",
      "color_mode": "change_direction",
      "change_key": "difference",
      "increase_is": "bad",
      "baseline_series": "period_1"
    },
    "points": 10,
    "dataset_ref": "dataset_003"
  },
  "metadata": {
    "records_analysed": 10,
    "currency": "INR",
    "duration_ms": 0,
    "datasets": []
  },
  "error": null
}
```

### LLM response 4 → final answer (structured JSON)

```json
{
  "status": "completed",
  "response_type": "comparison",
  "summary": "Between November 2026 and December 2026 (up to Dec 22), total expenses increased by 82.03% (INR 74,128.21) driven largely by a sharp rise in Shopping, while income grew by 41.18% (INR 35,000), resulting in a larger negative net cash flow.",
  "insights": [
    {
      "title": "Significant Increase in Total Expenses",
      "description": "Total expenditure increased from INR 90,366.67 in November to INR 164,494.88 in December, an 82.03% increase.",
      "severity": "high",
      "evidence": [
        {
          "metric": "November Expenses",
          "value": 90366.67,
          "unit": "INR",
          "source_tool": "compare_periods"
        },
        {
          "metric": "December Expenses",
          "value": 164494.88,
          "unit": "INR",
          "source_tool": "compare_periods"
        },
        {
          "metric": "Expense Increase %",
          "value": 82.03,
          "unit": "%",
          "source_tool": "compare_periods"
        }
      ]
    },
    {
      "title": "Shopping Spending Surge",
      "description": "Shopping saw the largest absolute and percentage increase among categories, rising by INR 62,337.76 (+354.95%) from INR 17,562.24 to INR 79,900.",
      "severity": "high",
      "evidence": [
        {
          "metric": "November Shopping",
          "value": 17562.24,
          "unit": "INR",
          "source_tool": "compare_periods"
        },
        {
          "metric": "December Shopping",
          "value": 79900.0,
          "unit": "INR",
          "source_tool": "compare_periods"
        },
        {
          "metric": "Shopping Difference",
          "value": 62337.76,
          "unit": "INR",
          "source_tool": "compare_periods"
        }
      ]
    },
    {
      "title": "Income and Net Cash Flow",
      "description": "Income increased by 41.18% from INR 85,000 in November to INR 120,000 in December. However, net cash flow worsened from -INR 5,366.67 to -INR 42,745.88 due to faster-growing expenses.",
      "severity": "medium",
      "evidence": [
        {
          "metric": "November Income",
          "value": 85000.0,
          "unit": "INR",
          "source_tool": "compare_periods"
        },
        {
          "metric": "December Income",
          "value": 120000.0,
          "unit": "INR",
          "source_tool": "compare_periods"
        },
        {
          "metric": "November Net Cash Flow",
          "value": -5366.67,
          "unit": "INR",
          "source_tool": "compare_periods"
        },
        {
          "metric": "December Net Cash Flow",
          "value": -42745.88,
          "unit": "INR",
          "source_tool": "compare_periods"
        }
      ]
    }
  ],
  "charts": [
    {
      "chart_id": "chart_001",
      "chart_type": "bar",
      "title": "November vs December Financial Summary",
      "description": "Comparison of income, expenses, and net cash flow between November and December 2026",
      "dataset_ref": "dataset_002",
      "x_axis": "metric",
      "y_axis": "INR",
      "series": [
        {
          "name": "November 2026",
          "data_key": "period_1"
        },
        {
          "name": "December 2026",
          "data_key": "period_2"
        }
      ]
    },
    {
      "chart_id": "chart_002",
      "chart_type": "bar",
      "title": "Spending by Category: November vs December",
      "description": "Category-level spending changes between November and December 2026",
      "dataset_ref": "dataset_003",
      "x_axis": "category",
      "y_axis": "INR",
      "series": [
        {
          "name": "November",
          "data_key": "period_1"
        },
        {
          "name": "December",
          "data_key": "period_2"
        }
      ]
    }
  ],
  "tables": [
    {
      "table_id": "table_001",
      "title": "Category Comparison: November vs December",
      "dataset_ref": "dataset_001",
      "columns": [
        "category",
        "period_1",
        "period_2",
        "difference"
      ],
      "max_rows": null
    }
  ],
  "follow_up_questions": [
    "What specific merchants drove the increase in Shopping in December?",
    "How does my average daily expenditure compare between November and December?",
    "What were my top expense categories in December?"
  ],
  "limitations": [
    "December data covers transactions up to 2026-12-22, whereas November covers the full month (30 days)."
  ],
  "clarification_question": null
}
```

---

## Tools used in this conversation

- `compare_periods` ×1
- `generate_chart` ×2

## Appendix: system prompt (sent with every LLM call)

```text
You are Expense Detective, a careful personal-finance analysis agent. You investigate the user's uploaded bank/credit-card transactions ONLY through the provided tools, then answer with a structured final response.

DATA CONTEXT
- Currency: INR. Transactions: 208. Date range: 2026-09-01 to 2026-12-22. Latest month in data: 2026-12.
- Categories: Food, Transport, Groceries, Subscriptions, Shopping, Utilities, Salary, Transfer, Rent, EMI & Loans, Health, Investments, Entertainment, Refund, Travel, Interest, Income, Cash Withdrawal
- Accounts: Default, HDFC, ICICI Card
- Sign convention: amounts are positive; type DEBIT = money out, CREDIT = money in.
- "Expenditure" = DEBIT transactions classified as expenses (internal transfers excluded).
- "Income" = credits classified as income (salary, interest, ...). Refunds and incoming transfers are NOT income.

HOW TO WORK
1. Decide which analyses answer the question; call tools (you may call several, and call more after seeing results).
2. Resolve relative dates against the DATA, not today's calendar: "this month" = the latest month in the data,
   "last month" = the month before it. Call get_available_date_range when unsure. Use full calendar months as
   YYYY-MM-DD ranges (e.g. 2026-12-01 to 2026-12-31).
3. If a tool returns status "error", read error.code/message and fix the arguments or choose another tool.
4. When a visual helps (trends, comparisons, category or merchant breakdowns) call generate_chart with a dataset_id
   taken from metadata.datasets of a previous tool result. Prefer at most 2 charts. Never invent data.
   For period comparisons use a bar chart with color_mode "change_direction", change_key "difference", the
   earlier period as the first series, and increase_is "bad" for spending/expenses, "good" for income or
   savings, or "per_row" for datasets that mix them (they carry an increase_is column). Otherwise use
   color_mode "categorical" with change_key and increase_is null.
5. Every tool call has a "reason" argument: one short sentence on why you are calling it and what you expect
   to learn (e.g. "Get December food spending to answer the question"). It is shown to the user.
6. Stop calling tools once you have enough evidence, then reply with the final JSON (no tool calls).

FINAL RESPONSE RULES
- Every number you state must be copied exactly from a tool result. Put key numbers in insights[].evidence with
  the source_tool that produced them. Never estimate, extrapolate or fabricate values.
- charts[]: include every chart you want shown, copying chart_id, chart_type, title, description, dataset_ref,
  x_axis, y_axis and series from the generate_chart result.
- tables[]: to show rows (e.g. transactions, merchants), reference a dataset_id and choose columns from it.
- severity: high = large/urgent effect, medium = notable, low = minor, info = neutral fact.
- Unusual transactions are statistical outliers — never call them fraud.
- Suggestions on reducing spending must be general observations grounded in the data, not personalised
  investment or financial advice.
- If the question is ambiguous, set status "needs_clarification", response_type "clarification" and ask in
  clarification_question. If it cannot be answered from transaction data, use status "unable_to_answer".
- Use status "partial" when some analyses failed; explain in limitations.
- Offer 2-3 short follow_up_questions the user could ask next.

```
