import json

import pytest

from app.data_store import load_transactions
from app.schemas import FinalResponse
from app.tools import REGISTRY, ToolContext, execute_tool, strict_schema


def ctx():
    return ToolContext(df=load_transactions(), currency="INR", run_id="test")


def _assert_strict(node):
    if isinstance(node, dict):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert set(node["required"]) == set(node["properties"])
        for v in node.values():
            _assert_strict(v)
    elif isinstance(node, list):
        for v in node:
            _assert_strict(v)


def test_registry_has_12_strict_tools():
    assert len(REGISTRY) == 12
    for spec in REGISTRY.values():
        _assert_strict(spec.definition()["parameters"])
    _assert_strict(strict_schema(FinalResponse))


def test_no_data_error():
    resp, _ = execute_tool("get_transaction_summary", {"start_date": None, "end_date": None, "account": None}, ctx(), 5)
    assert resp.status == "error" and resp.error.code == "NO_DATA"


def test_unknown_tool_and_bad_args(loaded):
    c = ctx()
    assert execute_tool("drop_tables", "{}", c, 5)[0].error.code == "UNKNOWN_TOOL"
    assert execute_tool("find_top_merchants", '{"limit": 500}', c, 5)[0].error.code == "INVALID_ARGUMENTS"
    assert execute_tool("find_top_merchants", "not json", c, 5)[0].error.code == "INVALID_ARGUMENTS"
    r, _ = execute_tool("analyse_spending_by_category", {"start_date": "2030-01-01", "end_date": "2030-02-01", "category": None}, c, 5)
    assert r.error.code == "INVALID_DATE_RANGE"


CALLS = {
    "get_transaction_summary": {"start_date": None, "end_date": None, "account": None},
    "analyse_spending_by_category": {"start_date": "2026-12-01", "end_date": "2026-12-31", "category": "food"},
    "analyse_spending_trend": {"start_date": None, "end_date": None, "interval": "monthly", "category": None},
    "compare_periods": {"period_1": {"label": "November", "start_date": "2026-11-01", "end_date": "2026-11-30"},
                        "period_2": {"label": "December", "start_date": "2026-12-01", "end_date": "2026-12-31"}, "category": None},
    "find_top_merchants": {"limit": 5, "start_date": None, "end_date": None, "category": None},
    "detect_unusual_transactions": {"start_date": None, "end_date": None, "category": None, "sensitivity": "medium"},
    "detect_recurring_payments": {"start_date": None, "end_date": None, "min_occurrences": None},
    "analyse_spending_by_day": {"start_date": None, "end_date": None, "category": None},
    "search_transactions": {"keyword": None, "merchant": None, "category": None, "min_amount": None, "max_amount": None,
                            "start_date": None, "end_date": None, "transaction_type": "DEBIT", "sort_by": "amount",
                            "sort_order": "desc", "limit": 5},
    "get_available_categories": {},
    "get_available_date_range": {},
}


@pytest.mark.parametrize("name", list(CALLS))
def test_each_tool_success(loaded, name):
    c = ctx()
    resp, args = execute_tool(name, json.dumps(CALLS[name]), c, 10)
    assert resp.status == "success", resp.error
    assert resp.execution_id.startswith("EXP-") and resp.metadata["currency"] == "INR"
    json.dumps(resp.model_dump(mode="json"))  # serialisable


def test_semantics(loaded):
    c = ctx()
    s = execute_tool("get_transaction_summary", CALLS["get_transaction_summary"], c, 5)[0].data
    df = load_transactions()
    assert s["total_income"] == round(df.loc[df.flow_class == "income", "amount"].sum(), 2)
    assert s["total_refunds"] > 0 and s["transfers_out"] >= 55000
    cmp = execute_tool("compare_periods", CALLS["compare_periods"], c, 5)[0].data
    assert cmp["expense_difference"] == round(cmp["period_2"]["expenses"] - cmp["period_1"]["expenses"], 2)
    assert cmp["biggest_increases"][0]["category"] == "Shopping"
    unusual = execute_tool("detect_unusual_transactions", CALLS["detect_unusual_transactions"], c, 5)[0].data
    assert any(f["transaction"]["merchant"] == "Apple Store" and f["severity"] == "high" for f in unusual["flagged"])
    rec = execute_tool("detect_recurring_payments", CALLS["detect_recurring_payments"], c, 5)[0].data
    merchants = {r["merchant"] for r in rec["recurring"]}
    assert {"Netflix", "Spotify", "Landlord"} <= merchants
    assert next(r for r in rec["recurring"] if r["merchant"] == "Netflix")["likely_subscription"]
    top = execute_tool("search_transactions", CALLS["search_transactions"], c, 5)[0].data
    assert top["transactions"][0]["amount"] == 79900


def test_generate_chart_uses_only_registered_datasets(loaded):
    c = ctx()
    resp = execute_tool("compare_periods", CALLS["compare_periods"], c, 5)[0]
    ds_id = resp.metadata["datasets"][0]["dataset_id"]
    base = {"chart_type": "bar", "title": "t", "description": "d", "dataset_ref": ds_id, "x_axis": "category", "y_axis": None,
            "series": [{"name": "Nov", "data_key": "period_1"}, {"name": "Dec", "data_key": "period_2"}],
            "group_by": None, "stacked": False, "sort": "desc", "max_points": 5,
            "color_mode": "categorical", "change_key": None, "increase_is": None}
    ok = execute_tool("generate_chart", base, c, 5)[0]
    assert ok.status == "success" and ok.data["chart"]["chart_id"] in c.charts
    assert c.datasets[ds_id].column_labels["period_1"] == "November"
    assert c.datasets[ok.data["dataset_ref"]].column_labels["period_2"] == "December"  # labels survive chart views
    with_colour = {**base, "series": [{"name": "Nov", "data_key": "period_1", "color": "#00ff00"}]}
    assert execute_tool("generate_chart", with_colour, c, 5)[0].error.code == "INVALID_ARGUMENTS"
    assert execute_tool("generate_chart", {**base, "dataset_ref": "dataset_999"}, c, 5)[0].error.code == "DATASET_NOT_FOUND"
    bad = {**base, "series": [{"name": "x", "data_key": "invented"}]}
    assert execute_tool("generate_chart", bad, c, 5)[0].error.code == "INVALID_CHART_CONFIG"
    pie = {**base, "chart_type": "pie"}
    assert execute_tool("generate_chart", pie, c, 5)[0].error.code == "INVALID_CHART_CONFIG"


def test_null_strings_normalised_and_category_error_lists_full_data(loaded):
    c = ctx()
    args = {**CALLS["search_transactions"], "keyword": "null", "merchant": "None", "category": "shopping"}
    r, parsed = execute_tool("search_transactions", args, c, 5)
    assert r.status == "success" and parsed["keyword"] is None and r.data["total_matches"] > 0
    r2, _ = execute_tool("search_transactions", {**args, "category": "Crypto"}, c, 5)
    assert r2.error.code == "NO_DATA" and "Shopping" in r2.error.message and "Food" in r2.error.message


def test_change_direction_colouring(loaded):
    c = ctx()
    resp = execute_tool("compare_periods", CALLS["compare_periods"], c, 5)[0]
    cats, totals = (d["dataset_id"] for d in resp.metadata["datasets"])
    base = {"chart_type": "bar", "title": "t", "description": "d", "dataset_ref": cats, "x_axis": "category", "y_axis": None,
            "series": [{"name": "Nov", "data_key": "period_1"}, {"name": "Dec", "data_key": "period_2"}],
            "group_by": None, "stacked": False, "sort": "none", "max_points": None,
            "color_mode": "change_direction", "change_key": "difference", "increase_is": "bad"}
    ok = execute_tool("generate_chart", base, c, 5)[0]
    assert ok.status == "success" and ok.data["chart"]["baseline_series"] == "period_1"
    # mixed metrics: income up is good, expenses up is bad -> per_row needs the dataset's increase_is column
    per_row = {**base, "dataset_ref": totals, "x_axis": "metric", "increase_is": "per_row"}
    assert execute_tool("generate_chart", per_row, c, 5)[0].status == "success"
    assert {r["metric"]: r["increase_is"] for r in c.datasets[totals].rows} == {"Expenses": "bad", "Income": "good", "Net cash flow": "good"}
    assert execute_tool("generate_chart", {**per_row, "dataset_ref": cats, "x_axis": "category"}, c, 5)[0].error.code == "INVALID_CHART_CONFIG"
    assert execute_tool("generate_chart", {**base, "change_key": None}, c, 5)[0].error.code == "INVALID_CHART_CONFIG"
    assert execute_tool("generate_chart", {**base, "chart_type": "line"}, c, 5)[0].error.code == "INVALID_CHART_CONFIG"
    stray = {**base, "color_mode": "categorical"}
    assert execute_tool("generate_chart", stray, c, 5)[0].error.code == "INVALID_CHART_CONFIG"


def test_every_tool_requires_a_reason():
    for spec in REGISTRY.values():
        params = spec.definition()["parameters"]
        assert params["properties"]["reason"]["type"] == "string" and params["required"][0] == "reason"
