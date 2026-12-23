"""Dashboard aggregation. Reuses the exact same analytical tools the agent uses, so numbers always agree."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from .data_store import apply_filters, load_transactions
from .schemas import ChartSpec, ChartType, Dataset, RenderableChart, SeriesSpec
from .tools import ToolContext
from .tools.analytics import (
    CategoryArgs,
    DayArgs,
    MerchantArgs,
    SummaryArgs,
    TrendArgs,
    analyse_spending_by_category,
    analyse_spending_by_day,
    analyse_spending_trend,
    find_top_merchants,
    get_transaction_summary,
)
from .tools.base import ToolExecutionError


class SummaryCards(BaseModel):
    total_income: float
    total_expenditure: float
    total_refunds: float
    net_cash_flow: float
    average_daily_expenditure: float
    largest_transaction_amount: float | None
    largest_transaction_label: str | None
    total_transactions: int
    date_start: str | None
    date_end: str | None


class FilterOptions(BaseModel):
    min_date: str | None
    max_date: str | None
    categories: list[str]
    accounts: list[str]
    merchants: list[str]


class DashboardResponse(BaseModel):
    has_data: bool
    currency: str
    cards: SummaryCards | None
    charts: list[RenderableChart]
    options: FilterOptions
    filtered_count: int


def _chart(ctx: ToolContext, ds: Dataset, ctype: ChartType, title: str, desc: str, x: str, series: list[tuple[str, str, str]]) -> RenderableChart:
    spec = ChartSpec(chart_id=ctx.next_chart_id(), chart_type=ctype, title=title, description=desc, dataset_ref=ds.dataset_id,
                     x_axis=x, y_axis=ctx.currency, series=[SeriesSpec(name=n, data_key=k, color=c) for n, k, c in series], unit=ctx.currency)
    return RenderableChart(spec=spec, dataset=ds)


def build_dashboard(currency: str, start_date: str | None, end_date: str | None, categories: list[str] | None,
                    accounts: list[str] | None, merchants: list[str] | None, txn_type: str | None) -> DashboardResponse:
    full = load_transactions()
    options = FilterOptions(
        min_date=full["date"].min().date().isoformat() if len(full) else None,
        max_date=full["date"].max().date().isoformat() if len(full) else None,
        categories=sorted(full["category"].unique().tolist()),
        accounts=sorted(full["account"].unique().tolist()),
        merchants=full.loc[full["flow_class"] == "expense", "merchant"].value_counts().head(300).index.tolist(),
    )
    df = apply_filters(full, start_date, end_date, categories, accounts, merchants, txn_type)
    if df.empty:
        return DashboardResponse(has_data=len(full) > 0, currency=currency, cards=None, charts=[], options=options, filtered_count=0)

    ctx = ToolContext(df=df, currency=currency, run_id="dashboard")
    charts: list[RenderableChart] = []

    def safe(fn, args) -> Any:
        try:
            return fn(args, ctx)
        except ToolExecutionError:
            return None

    summary = safe(get_transaction_summary, SummaryArgs(start_date=None, end_date=None, account=None))
    cards = None
    if summary:
        s = summary.data
        largest = s.largest_expense or s.largest_credit
        cards = SummaryCards(total_income=s.total_income, total_expenditure=s.total_expenses, total_refunds=s.total_refunds,
                             net_cash_flow=s.net_cash_flow, average_daily_expenditure=s.average_daily_expenditure,
                             largest_transaction_amount=largest.amount if largest else None,
                             largest_transaction_label=f"{largest.merchant} · {largest.date}" if largest else None,
                             total_transactions=s.transaction_count, date_start=s.date_range.start_date, date_end=s.date_range.end_date)

    monthly = safe(analyse_spending_trend, TrendArgs(start_date=None, end_date=None, interval="monthly", category=None))
    if monthly:
        ds = monthly.datasets[0]
        charts.append(_chart(ctx, ds, ChartType.bar, "Monthly income vs expenditure", "Income and expenditure per month", "period",
                             [("Income", "income", "#257de0"), ("Expenditure", "expenditure", "#f47230")]))
    cat = safe(analyse_spending_by_category, CategoryArgs(start_date=None, end_date=None, category=None))
    if cat:
        charts.append(_chart(ctx, cat.datasets[0], ChartType.donut, "Spending by category", "Share of total expenditure", "category",
                             [("Expenditure", "amount", "#257de0")]))
    daily = safe(analyse_spending_trend, TrendArgs(start_date=None, end_date=None, interval="daily", category=None))
    if daily:
        charts.append(_chart(ctx, daily.datasets[0], ChartType.area, "Daily expenditure trend", "Expenditure per day", "period",
                             [("Expenditure", "expenditure", "#f47230")]))
    merch = safe(find_top_merchants, MerchantArgs(limit=10, start_date=None, end_date=None, category=None))
    if merch:
        charts.append(_chart(ctx, merch.datasets[0], ChartType.bar, "Top merchants", "Top 10 merchants by expenditure", "merchant",
                             [("Expenditure", "amount", "#257de0")]))
    day = safe(analyse_spending_by_day, DayArgs(start_date=None, end_date=None, category=None))
    if day:
        charts.append(_chart(ctx, day.datasets[1], ChartType.bar, "Weekday vs weekend spending", "Average expenditure per calendar day", "segment",
                             [("Avg per day", "average_per_day", "#257de0")]))
        charts.append(_chart(ctx, day.datasets[0], ChartType.bar, "Spending by day of week", "Total expenditure by weekday", "day",
                             [("Total", "total", "#257de0")]))
    if monthly:
        charts.append(_chart(ctx, monthly.datasets[0], ChartType.line, "Monthly cash-flow trend", "Net cash flow per month (income + refunds + other credits − expenditure)",
                             "period", [("Net cash flow", "net", "#257de0")]))
    return DashboardResponse(has_data=True, currency=currency, cards=cards, charts=charts, options=options, filtered_count=len(df))
