# Example 1: Food spending in December, with a follow-up

- Conversation: `CONV-9ffa2e1169`
- Model: `gemini-3.5-flash-lite` (Google Gemini, native function calling, VALIDATED mode)
- Tools offered on every LLM call: 12 (`get_transaction_summary`, `analyse_spending_by_category`, `analyse_spending_trend`, `compare_periods`, `find_top_merchants`, `detect_unusual_transactions`, `detect_recurring_payments`, `analyse_spending_by_day`, `search_transactions`, `get_available_categories`, `get_available_date_range`, `generate_chart`)
- Every LLM call carries the system prompt, the tool declarations and **all past interaction** of the conversation: earlier queries, LLM responses, tool calls, tool results and final answers.

## Query 1: How much did I spend on food in December?

Run `RUN-4caf826739`: completed, 4 LLM calls, 3 tool calls, 6.4s

**User query:** How much did I spend on food in December?

### LLM response 1 → tool call, 4642 prompt tokens, 1301 ms

- Tool: **`get_available_date_range`**  
  Reason: _Determine date range and complete months in the dataset._

```json
{}
```

#### Tool result: `get_available_date_range`

```json
{
  "status": "success",
  "tool_name": "get_available_date_range",
  "execution_id": "EXP-001",
  "data": {
    "earliest_date": "2026-09-01",
    "latest_date": "2026-12-22",
    "days_covered": 113,
    "transaction_count": 208,
    "months_available": [
      "2026-09",
      "2026-10",
      "2026-11",
      "2026-12"
    ],
    "complete_months": [
      "2026-09",
      "2026-10",
      "2026-11"
    ],
    "weeks_covered": 16,
    "accounts": [
      "Default",
      "HDFC",
      "ICICI Card"
    ],
    "recommended_intervals": [
      "weekly",
      "monthly"
    ]
  },
  "metadata": {
    "records_analysed": 208,
    "currency": "INR",
    "duration_ms": 1,
    "datasets": []
  },
  "error": null
}
```

### LLM response 2 → tool call, 4908 prompt tokens, 1141 ms

- Tool: **`analyse_spending_by_category`**  
  Reason: _Get food spending in December 2026._

```json
{
  "end_date": "2026-12-31",
  "category": "Food",
  "start_date": "2026-12-01"
}
```

#### Tool result: `analyse_spending_by_category`

```json
{
  "status": "success",
  "tool_name": "analyse_spending_by_category",
  "execution_id": "EXP-002",
  "data": {
    "date_range": {
      "start_date": "2026-12-01",
      "end_date": "2026-12-31"
    },
    "total_expenditure": 164494.88,
    "total_income": 120000.0,
    "focus_category": "Food",
    "categories": [
      {
        "category": "Food",
        "total_expenditure": 17229.43,
        "transaction_count": 16,
        "percentage_of_expenditure": 10.47,
        "percentage_of_income": 14.36,
        "average_transaction": 1076.84
      }
    ],
    "top_merchants_in_focus_category": [
      {
        "merchant": "Swiggy",
        "total_expenditure": 11669.17,
        "transaction_count": 8
      },
      {
        "merchant": "Starbucks",
        "total_expenditure": 3244.03,
        "transaction_count": 4
      },
      {
        "merchant": "Zomato",
        "total_expenditure": 1936.23,
        "transaction_count": 3
      },
      {
        "merchant": "Starbucks Mg Road",
        "total_expenditure": 380.0,
        "transaction_count": 1
      }
    ]
  },
  "metadata": {
    "records_analysed": 16,
    "currency": "INR",
    "duration_ms": 4,
    "datasets": [
      {
        "dataset_id": "dataset_001",
        "description": "Expenditure by category 2026-12-01..2026-12-31",
        "columns": [
          "category",
          "amount",
          "transactions",
          "percentage"
        ],
        "row_count": 1
      },
      {
        "dataset_id": "dataset_002",
        "description": "Top merchants in Food",
        "columns": [
          "merchant",
          "amount",
          "transactions"
        ],
        "row_count": 4
      }
    ],
    "notes": [
      "Requested range partially outside available data (2026-09-01..2026-12-22); only overlapping dates analysed."
    ]
  },
  "error": null
}
```

### LLM response 3 → tool call, 5459 prompt tokens, 1475 ms

- Tool: **`generate_chart`**  
  Reason: _Generate a chart of top merchants in Food for December._

```json
{
  "change_key": null,
  "series": [
    {
      "name": "Spending",
      "data_key": "amount"
    }
  ],
  "title": "Food Spending by Merchant in December",
  "x_axis": "merchant",
  "description": "Breakdown of December food expenditure by merchant",
  "group_by": null,
  "increase_is": null,
  "chart_type": "bar",
  "stacked": false,
  "color_mode": "categorical",
  "y_axis": "Amount (INR)",
  "sort": "desc",
  "max_points": null,
  "dataset_ref": "dataset_002"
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
      "chart_id": "chart_001",
      "chart_type": "bar",
      "title": "Food Spending by Merchant in December",
      "description": "Breakdown of December food expenditure by merchant",
      "dataset_ref": "dataset_003",
      "x_axis": "merchant",
      "y_axis": "Amount (INR)",
      "series": [
        {
          "name": "Spending",
          "data_key": "amount",
          "color": "#257de0"
        }
      ],
      "stacked": false,
      "unit": "INR",
      "color_mode": "categorical",
      "change_key": null,
      "increase_is": null,
      "baseline_series": null
    },
    "points": 4,
    "dataset_ref": "dataset_003"
  },
  "metadata": {
    "records_analysed": 4,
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
  "response_type": "analysis",
  "summary": "You spent a total of 17,229.43 INR on food in December 2026 across 16 transactions.",
  "insights": [
    {
      "title": "December Food Expenditure",
      "description": "Total spending on food in December reached 17,229.43 INR, which accounts for 10.47% of your total expenditure.",
      "severity": "info",
      "evidence": [
        {
          "metric": "Food expenditure in December",
          "value": 17229.43,
          "unit": "INR",
          "source_tool": "analyse_spending_by_category"
        },
        {
          "metric": "Food transaction count in December",
          "value": 16.0,
          "unit": "transactions",
          "source_tool": "analyse_spending_by_category"
        },
        {
          "metric": "Percentage of total expenditure",
          "value": 10.47,
          "unit": "%",
          "source_tool": "analyse_spending_by_category"
        }
      ]
    },
    {
      "title": "Top Food Merchants",
      "description": "Swiggy was your highest food merchant with 11,669.17 INR across 8 transactions, followed by Starbucks.",
      "severity": "info",
      "evidence": [
        {
          "metric": "Swiggy spending",
          "value": 11669.17,
          "unit": "INR",
          "source_tool": "analyse_spending_by_category"
        }
      ]
    }
  ],
  "charts": [
    {
      "chart_id": "chart_001",
      "chart_type": "bar",
      "title": "Food Spending by Merchant in December",
      "description": "Breakdown of December food expenditure by merchant",
      "dataset_ref": "dataset_003",
      "x_axis": "merchant",
      "y_axis": "Amount (INR)",
      "series": [
        {
          "name": "Spending",
          "data_key": "amount"
        }
      ]
    }
  ],
  "tables": [
    {
      "table_id": "table_001",
      "title": "Top Food Merchants in December",
      "dataset_ref": "dataset_002",
      "columns": [
        "merchant",
        "amount",
        "transactions"
      ],
      "max_rows": null
    }
  ],
  "follow_up_questions": [
    "How does my December food spending compare to November?",
    "What were my largest individual food transactions in December?",
    "What is my average monthly spending on food?"
  ],
  "limitations": [
    "December data is partially available up to 2026-12-22."
  ],
  "clarification_question": null
}
```

---

## Query 2: Which merchant made up most of that?

Run `RUN-94e0f3ead2`: completed, 3 LLM calls, 2 tool calls, 5.7s

**User query:** Which merchant made up most of that?

### LLM response 1 → tool call, 6257 prompt tokens, 1429 ms

- Tool: **`find_top_merchants`**  
  Reason: _Find top merchants for food in December 2026._

```json
{
  "limit": 5,
  "end_date": "2026-12-31",
  "start_date": "2026-12-01",
  "category": "Food"
}
```

#### Tool result: `find_top_merchants`

```json
{
  "status": "success",
  "tool_name": "find_top_merchants",
  "execution_id": "EXP-001",
  "data": {
    "date_range": {
      "start_date": "2026-12-01",
      "end_date": "2026-12-31"
    },
    "category": "Food",
    "total_expenditure": 17229.43,
    "merchant_count": 4,
    "merchants": [
      {
        "rank": 1,
        "merchant": "Swiggy",
        "total_expenditure": 11669.17,
        "transaction_count": 8,
        "average_transaction": 1458.65,
        "share_of_expenditure_pct": 67.73,
        "primary_category": "Food",
        "first_date": "2026-12-02",
        "last_date": "2026-12-22"
      },
      {
        "rank": 2,
        "merchant": "Starbucks",
        "total_expenditure": 3244.03,
        "transaction_count": 4,
        "average_transaction": 811.01,
        "share_of_expenditure_pct": 18.83,
        "primary_category": "Food",
        "first_date": "2026-12-01",
        "last_date": "2026-12-12"
      },
      {
        "rank": 3,
        "merchant": "Zomato",
        "total_expenditure": 1936.23,
        "transaction_count": 3,
        "average_transaction": 645.41,
        "share_of_expenditure_pct": 11.24,
        "primary_category": "Food",
        "first_date": "2026-12-08",
        "last_date": "2026-12-22"
      },
      {
        "rank": 4,
        "merchant": "Starbucks Mg Road",
        "total_expenditure": 380.0,
        "transaction_count": 1,
        "average_transaction": 380.0,
        "share_of_expenditure_pct": 2.21,
        "primary_category": "Food",
        "first_date": "2026-12-22",
        "last_date": "2026-12-22"
      }
    ]
  },
  "metadata": {
    "records_analysed": 16,
    "currency": "INR",
    "duration_ms": 8,
    "datasets": [
      {
        "dataset_id": "dataset_001",
        "description": "Top 4 merchants by expenditure",
        "columns": [
          "merchant",
          "amount",
          "transactions",
          "average"
        ],
        "row_count": 4
      }
    ],
    "notes": [
      "Requested range partially outside available data (2026-09-01..2026-12-22); only overlapping dates analysed."
    ]
  },
  "error": null
}
```

### LLM response 2 → tool call, 6954 prompt tokens, 1447 ms

- Tool: **`generate_chart`**  
  Reason: _Generate a pie chart of top food merchants in December._

```json
{
  "x_axis": "merchant",
  "title": "December Food Expenditure by Merchant",
  "color_mode": "categorical",
  "series": [
    {
      "data_key": "amount",
      "name": "Expenditure"
    }
  ],
  "sort": "desc",
  "description": "Proportion of December food expenditure by merchant",
  "y_axis": null,
  "group_by": null,
  "stacked": false,
  "increase_is": null,
  "dataset_ref": "dataset_001",
  "change_key": null,
  "max_points": null,
  "chart_type": "pie"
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
      "chart_type": "pie",
      "title": "December Food Expenditure by Merchant",
      "description": "Proportion of December food expenditure by merchant",
      "dataset_ref": "dataset_002",
      "x_axis": "merchant",
      "y_axis": null,
      "series": [
        {
          "name": "Expenditure",
          "data_key": "amount",
          "color": "#257de0"
        }
      ],
      "stacked": false,
      "unit": "INR",
      "color_mode": "categorical",
      "change_key": null,
      "increase_is": null,
      "baseline_series": null
    },
    "points": 4,
    "dataset_ref": "dataset_002"
  },
  "metadata": {
    "records_analysed": 4,
    "currency": "INR",
    "duration_ms": 0,
    "datasets": []
  },
  "error": null
}
```

### LLM response 3 → final answer (structured JSON)

```json
{
  "status": "completed",
  "response_type": "analysis",
  "summary": "Swiggy made up the largest share of your food spending in December, accounting for 11,669.17 INR (67.73% of your total food expenditure) across 8 transactions.",
  "insights": [
    {
      "title": "Top Food Merchant: Swiggy",
      "description": "Swiggy was your top food merchant in December, taking up 67.73% of your total food expenses with 8 transactions totalling 11,669.17 INR.",
      "severity": "info",
      "evidence": [
        {
          "metric": "Swiggy total expenditure",
          "value": 11669.17,
          "unit": "INR",
          "source_tool": "find_top_merchants"
        },
        {
          "metric": "Swiggy share of expenditure",
          "value": 67.73,
          "unit": "%",
          "source_tool": "find_top_merchants"
        },
        {
          "metric": "Swiggy transaction count",
          "value": 8.0,
          "unit": "transactions",
          "source_tool": "find_top_merchants"
        }
      ]
    },
    {
      "title": "Other Significant Food Merchants",
      "description": "Starbucks was the second largest food merchant at 3,244.03 INR (18.83%), followed by Zomato at 1,936.23 INR (11.24%).",
      "severity": "info",
      "evidence": [
        {
          "metric": "Starbucks total expenditure",
          "value": 3244.03,
          "unit": "INR",
          "source_tool": "find_top_merchants"
        },
        {
          "metric": "Starbucks share of expenditure",
          "value": 18.83,
          "unit": "%",
          "source_tool": "find_top_merchants"
        },
        {
          "metric": "Zomato total expenditure",
          "value": 1936.23,
          "unit": "INR",
          "source_tool": "find_top_merchants"
        },
        {
          "metric": "Zomato share of expenditure",
          "value": 11.24,
          "unit": "%",
          "source_tool": "find_top_merchants"
        }
      ]
    }
  ],
  "charts": [
    {
      "chart_id": "chart_001",
      "chart_type": "pie",
      "title": "December Food Expenditure by Merchant",
      "description": "Proportion of December food expenditure by merchant",
      "dataset_ref": "dataset_002",
      "x_axis": "merchant",
      "y_axis": null,
      "series": [
        {
          "name": "Expenditure",
          "data_key": "amount"
        }
      ]
    }
  ],
  "tables": [
    {
      "table_id": "table_001",
      "title": "Top Food Merchants in December",
      "dataset_ref": "dataset_001",
      "columns": [
        "merchant",
        "amount",
        "transactions",
        "average"
      ],
      "max_rows": null
    }
  ],
  "follow_up_questions": [
    "How does my Swiggy spending compare to previous months?",
    "What were my individual Swiggy transactions in December?",
    "How much did I spend on delivery apps vs cafes in December?"
  ],
  "limitations": [
    "December data is partially available up to 2026-12-22."
  ],
  "clarification_question": null
}
```

---

## Tools used in this conversation

- `get_available_date_range` ×1
- `analyse_spending_by_category` ×1
- `generate_chart` ×2
- `find_top_merchants` ×1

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
