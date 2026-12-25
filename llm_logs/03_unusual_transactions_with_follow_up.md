# Example 3: Unusual transactions, with a follow-up

- Conversation: `CONV-77f4018632`
- Model: `gemini-3.5-flash-lite` (Google Gemini, native function calling, VALIDATED mode)
- Tools offered on every LLM call: 12 (`get_transaction_summary`, `analyse_spending_by_category`, `analyse_spending_trend`, `compare_periods`, `find_top_merchants`, `detect_unusual_transactions`, `detect_recurring_payments`, `analyse_spending_by_day`, `search_transactions`, `get_available_categories`, `get_available_date_range`, `generate_chart`)
- Every LLM call carries the system prompt, the tool declarations and **all past interaction** of the conversation: earlier queries, LLM responses, tool calls, tool results and final answers.

## Query 1: Identify unusual transactions

Run `RUN-8d5d573bc8`: completed, 2 LLM calls, 1 tool calls, 3.8s

**User query:** Identify unusual transactions

### LLM response 1 → tool call, 4635 prompt tokens, 1174 ms

- Tool: **`detect_unusual_transactions`**  
  Reason: _Find all unusual or outlier transactions across all categories and dates._

```json
{
  "end_date": null,
  "start_date": null,
  "sensitivity": "medium",
  "category": null
}
```

#### Tool result: `detect_unusual_transactions`

```json
{
  "status": "success",
  "tool_name": "detect_unusual_transactions",
  "execution_id": "EXP-001",
  "data": {
    "date_range": {
      "start_date": "2026-09-01",
      "end_date": "2026-12-22"
    },
    "expenses_analysed": 193,
    "q1": 415.57,
    "q3": 1605.05,
    "iqr_upper_fence": 3389.27,
    "mean_expense": 2263.81,
    "std_expense": 6701.22,
    "z_threshold": 2.5,
    "flagged_count": 19,
    "flagged": [
      {
        "transaction": {
          "transaction_id": "T0186",
          "date": "2026-12-13",
          "description": "iPhone purchase - Apple Store",
          "merchant": "Apple Store",
          "category": "Shopping",
          "account": "ICICI Card",
          "amount": 79900.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "high",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 79900.0
          },
          {
            "method": "z_score",
            "detail": "z-score 11.59 exceeds 2.5",
            "threshold": 2.5,
            "observed": 11.59
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0195",
          "date": "2026-12-19",
          "description": "Swiggy Order - party",
          "merchant": "Swiggy",
          "category": "Food",
          "account": "ICICI Card",
          "amount": 6200.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "high",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 6200.0
          },
          {
            "method": "merchant_deviation",
            "detail": "9.1× the usual amount at Swiggy (median 684.11)",
            "threshold": 1368.22,
            "observed": 6200.0
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0002",
          "date": "2026-09-01",
          "description": "House Rent - Landlord",
          "merchant": "Landlord",
          "category": "Rent",
          "account": "HDFC",
          "amount": 22000.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "medium",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 22000.0
          },
          {
            "method": "z_score",
            "detail": "z-score 2.95 exceeds 2.5",
            "threshold": 2.5,
            "observed": 2.95
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0053",
          "date": "2026-10-01",
          "description": "House Rent - Landlord",
          "merchant": "Landlord",
          "category": "Rent",
          "account": "HDFC",
          "amount": 22000.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "medium",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 22000.0
          },
          {
            "method": "z_score",
            "detail": "z-score 2.95 exceeds 2.5",
            "threshold": 2.5,
            "observed": 2.95
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0112",
          "date": "2026-11-01",
          "description": "House Rent - Landlord",
          "merchant": "Landlord",
          "category": "Rent",
          "account": "HDFC",
          "amount": 22000.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "medium",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 22000.0
          },
          {
            "method": "z_score",
            "detail": "z-score 2.95 exceeds 2.5",
            "threshold": 2.5,
            "observed": 2.95
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0159",
          "date": "2026-12-01",
          "description": "House Rent - Landlord",
          "merchant": "Landlord",
          "category": "Rent",
          "account": "HDFC",
          "amount": 22000.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "medium",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 22000.0
          },
          {
            "method": "z_score",
            "detail": "z-score 2.95 exceeds 2.5",
            "threshold": 2.5,
            "observed": 2.95
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0087",
          "date": "2026-10-18",
          "description": "Flight tickets IndiGo",
          "merchant": "IndiGo",
          "category": "Travel",
          "account": "ICICI Card",
          "amount": 14800.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "medium",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 14800.0
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0011",
          "date": "2026-09-05",
          "description": "Car Loan EMI",
          "merchant": "HDFC Auto Loan",
          "category": "EMI & Loans",
          "account": "HDFC",
          "amount": 12500.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "medium",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 12500.0
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0062",
          "date": "2026-10-05",
          "description": "Car Loan EMI",
          "merchant": "HDFC Auto Loan",
          "category": "EMI & Loans",
          "account": "HDFC",
          "amount": 12500.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "medium",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 12500.0
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0118",
          "date": "2026-11-05",
          "description": "Car Loan EMI",
          "merchant": "HDFC Auto Loan",
          "category": "EMI & Loans",
          "account": "HDFC",
          "amount": 12500.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "medium",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 12500.0
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0170",
          "date": "2026-12-05",
          "description": "Car Loan EMI",
          "merchant": "HDFC Auto Loan",
          "category": "EMI & Loans",
          "account": "HDFC",
          "amount": 12500.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "medium",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 12500.0
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0129",
          "date": "2026-11-09",
          "description": "Diwali shopping - Myntra",
          "merchant": "Myntra",
          "category": "Shopping",
          "account": "ICICI Card",
          "amount": 9800.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "medium",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 9800.0
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0028",
          "date": "2026-09-15",
          "description": "SIP Mutual Fund",
          "merchant": "Groww",
          "category": "Investments",
          "account": "HDFC",
          "amount": 5000.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "low",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 5000.0
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0078",
          "date": "2026-10-15",
          "description": "SIP Mutual Fund",
          "merchant": "Groww",
          "category": "Investments",
          "account": "HDFC",
          "amount": 5000.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "low",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 5000.0
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0140",
          "date": "2026-11-15",
          "description": "SIP Mutual Fund",
          "merchant": "Groww",
          "category": "Investments",
          "account": "HDFC",
          "amount": 5000.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "low",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 5000.0
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0188",
          "date": "2026-12-15",
          "description": "SIP Mutual Fund",
          "merchant": "Groww",
          "category": "Investments",
          "account": "HDFC",
          "amount": 5000.0,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "low",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 5000.0
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0122",
          "date": "2026-11-07",
          "description": "Amazon Purchase",
          "merchant": "Amazon",
          "category": "Shopping",
          "account": "ICICI Card",
          "amount": 3468.05,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "low",
        "reasons": [
          {
            "method": "iqr",
            "detail": "Amount above Q3 + 1.5×IQR",
            "threshold": 3389.27,
            "observed": 3468.05
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0175",
          "date": "2026-12-06",
          "description": "Swiggy Order",
          "merchant": "Swiggy",
          "category": "Food",
          "account": "ICICI Card",
          "amount": 1428.02,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "low",
        "reasons": [
          {
            "method": "merchant_deviation",
            "detail": "2.1× the usual amount at Swiggy (median 684.11)",
            "threshold": 1368.22,
            "observed": 1428.02
          }
        ]
      },
      {
        "transaction": {
          "transaction_id": "T0183",
          "date": "2026-12-11",
          "description": "Starbucks Order",
          "merchant": "Starbucks",
          "category": "Food",
          "account": "ICICI Card",
          "amount": 1180.59,
          "type": "DEBIT",
          "flow_class": "expense"
        },
        "severity": "low",
        "reasons": [
          {
            "method": "merchant_deviation",
            "detail": "2.2× the usual amount at Starbucks (median 537.4)",
            "threshold": 1074.8,
            "observed": 1180.59
          }
        ]
      }
    ],
    "disclaimer": "Statistical outliers only — unusual does not mean fraudulent or incorrect."
  },
  "metadata": {
    "records_analysed": 193,
    "currency": "INR",
    "duration_ms": 33,
    "datasets": [
      {
        "dataset_id": "dataset_001",
        "description": "Flagged unusual expenses",
        "columns": [
          "date",
          "merchant",
          "description",
          "category",
          "amount",
          "severity",
          "reasons"
        ],
        "row_count": 19
      }
    ]
  },
  "error": null
}
```

### LLM response 2 → final answer (structured JSON)

```json
{
  "status": "completed",
  "response_type": "analysis",
  "summary": "19 statistical outlier transactions were flagged, led by a high-severity Apple Store purchase of INR 79,900 and a large Swiggy party order of INR 6,200. Regular high-value expenses such as rent, loan EMIs, and mutual fund SIPs also appear as statistical outliers due to their fixed large amounts relative to typical daily spending.",
  "insights": [
    {
      "title": "Apple Store Purchase",
      "description": "An exceptionally large shopping expense of INR 79,900 at Apple Store on 2026-12-13, representing the highest z-score outlier in the dataset.",
      "severity": "high",
      "evidence": [
        {
          "metric": "Apple Store purchase amount",
          "value": 79900.0,
          "unit": "INR",
          "source_tool": "detect_unusual_transactions"
        }
      ]
    },
    {
      "title": "Swiggy Party Order",
      "description": "A food expense of INR 6,200 at Swiggy on 2026-12-19, which is 9.1 times the usual median amount for Swiggy orders.",
      "severity": "high",
      "evidence": [
        {
          "metric": "Swiggy party order amount",
          "value": 6200.0,
          "unit": "INR",
          "source_tool": "detect_unusual_transactions"
        }
      ]
    },
    {
      "title": "Recurring Fixed Outliers (Rent & EMIs)",
      "description": "Monthly rent payments of INR 22,000 and car loan EMIs of INR 12,500 consistently trigger outlier detection as their fixed amounts exceed the interquartile range upper fence of INR 3,389.27.",
      "severity": "medium",
      "evidence": [
        {
          "metric": "Monthly House Rent",
          "value": 22000.0,
          "unit": "INR",
          "source_tool": "detect_unusual_transactions"
        },
        {
          "metric": "Car Loan EMI",
          "value": 12500.0,
          "unit": "INR",
          "source_tool": "detect_unusual_transactions"
        }
      ]
    }
  ],
  "charts": [],
  "tables": [
    {
      "table_id": "table_unusual_transactions",
      "title": "Flagged Unusual Transactions",
      "dataset_ref": "dataset_001",
      "columns": [
        "date",
        "merchant",
        "description",
        "category",
        "amount",
        "severity"
      ],
      "max_rows": 25
    }
  ],
  "follow_up_questions": [
    "What were my top spending categories in December 2026?",
    "How much did I spend on Shopping overall?",
    "What are my recurring monthly payments?"
  ],
  "limitations": [
    "Outlier detection relies entirely on statistical thresholds (IQR and z-scores) over the provided date range and does not imply fraudulent activity."
  ],
  "clarification_question": null
}
```

---

## Query 2: Why was the biggest one flagged?

Run `RUN-e60dba2f08`: completed, 1 LLM calls, 0 tool calls, 3.3s

**User query:** Why was the biggest one flagged?

### LLM response 1 → final answer (structured JSON)

```json
{
  "status": "completed",
  "response_type": "analysis",
  "summary": "The largest transaction, an INR 79,900 purchase at Apple Store on 2026-12-13, was flagged as a high-severity statistical outlier because its amount vastly exceeded the interquartile range upper fence (INR 3,389.27) and produced a z-score of 11.59, far above the standard threshold of 2.5.",
  "insights": [
    {
      "title": "Apple Store Outlier Reasons",
      "description": "The transaction of INR 79,900 at Apple Store exceeded the IQR upper threshold of INR 3,389.27 and had a z-score of 11.59.",
      "severity": "high",
      "evidence": [
        {
          "metric": "Apple Store transaction amount",
          "value": 79900.0,
          "unit": "INR",
          "source_tool": "detect_unusual_transactions"
        },
        {
          "metric": "IQR upper threshold",
          "value": 3389.27,
          "unit": "INR",
          "source_tool": "detect_unusual_transactions"
        },
        {
          "metric": "Z-score",
          "value": 11.59,
          "unit": null,
          "source_tool": "detect_unusual_transactions"
        }
      ]
    }
  ],
  "charts": [],
  "tables": [],
  "follow_up_questions": [
    "What were my other high-severity unusual transactions?",
    "How much did I spend on Shopping in December 2026?",
    "What is my average transaction amount?"
  ],
  "limitations": [
    "Outlier detection relies purely on statistical thresholds and does not evaluate the intent or validity of the purchase."
  ],
  "clarification_question": null
}
```

---

## Tools used in this conversation

- `detect_unusual_transactions` ×1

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
