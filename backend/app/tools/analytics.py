"""Analytical tools (1-9, 11, 12). Each is a pure function over the request's ToolContext.

All monetary outputs are positive magnitudes rounded to 2 dp; "expenditure" means flow_class == 'expense'
(internal transfers excluded) and "income" means flow_class == 'income' (refunds/transfers excluded).
"""
from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from ..schemas import ToolErrorCode
from .base import StrictArgs, ToolContext, ToolExecutionError, ToolResult, register

DATE_DESC = "Inclusive date in YYYY-MM-DD format, or null to use the earliest/latest available transaction date."


def m(x: float | int | None) -> float:
    """Money rounding used for every output value."""
    return float(round(float(x or 0.0), 2))


def pct(part: float, whole: float) -> float | None:
    return None if not whole else float(round(part / whole * 100, 2))


def change_pct(new: float, old: float) -> float | None:
    return None if not old else float(round((new - old) / abs(old) * 100, 2))


Strict = StrictArgs


class DateRange(BaseModel):
    start_date: str
    end_date: str


class TransactionRecord(BaseModel):
    transaction_id: str
    date: str
    description: str
    merchant: str
    category: str
    account: str
    amount: float
    type: Literal["DEBIT", "CREDIT"]
    flow_class: str


def records(df: pd.DataFrame) -> list[TransactionRecord]:
    return [
        TransactionRecord(transaction_id=str(r.transaction_id), date=r.date.date().isoformat(), description=r.description,
                          merchant=r.merchant, category=r.category, account=r.account, amount=m(r.amount), type=r.type,
                          flow_class=r.flow_class)
        for r in df.itertuples()
    ]


def _match_category(df: pd.DataFrame, category: str | None, ctx: ToolContext) -> tuple[pd.DataFrame, str | None]:
    """Filter ``df`` to a category, resolving the name case-insensitively against the FULL dataset."""
    if not category:
        return df, None
    available = sorted(ctx.df["category"].unique())
    lookup = {c.lower(): c for c in available}
    actual = lookup.get(category.strip().lower())
    if actual is None:
        raise ToolExecutionError(ToolErrorCode.NO_DATA,
                                 f"Category '{category}' does not exist. Available categories: {', '.join(available)}")
    return df[df["category"] == actual], actual


def _in_range(ctx: ToolContext, start: str | None, end: str | None) -> tuple[pd.DataFrame, DateRange, list[str]]:
    s, e, notes = ctx.resolve_range(start, end)
    df = ctx.df[(ctx.df["date"] >= s) & (ctx.df["date"] <= e)]
    return df, DateRange(start_date=s.date().isoformat(), end_date=e.date().isoformat()), notes


# =========================================================== 1. get_transaction_summary


class SummaryArgs(Strict):
    start_date: str | None = Field(description=DATE_DESC)
    end_date: str | None = Field(description=DATE_DESC)
    account: str | None = Field(description="Restrict to one account name, or null for all accounts")


class SummaryOutput(BaseModel):
    date_range: DateRange
    days_covered: int
    total_income: float
    total_expenses: float
    total_refunds: float
    other_credits: float
    transfers_in: float
    transfers_out: float
    net_cash_flow: float = Field(description="income + refunds + other credits - expenses (transfers excluded)")
    savings_rate_pct: float | None
    transaction_count: int
    expense_count: int
    income_count: int
    average_transaction_amount: float
    average_expense_amount: float
    average_daily_expenditure: float
    largest_expense: TransactionRecord | None
    largest_credit: TransactionRecord | None
    accounts: list[str]


@register("get_transaction_summary",
          "Overall financial summary for a date range: total income, total expenses, refunds, net cash flow, averages, "
          "transaction counts and the largest transactions. Good first call for broad questions.",
          SummaryArgs, SummaryOutput)
def get_transaction_summary(args: SummaryArgs, ctx: ToolContext) -> ToolResult:
    df, rng, notes = _in_range(ctx, args.start_date, args.end_date)
    if args.account:
        lookup = {a.lower(): a for a in ctx.df["account"].unique()}
        acc = lookup.get(args.account.lower())
        if acc is None:
            raise ToolExecutionError(ToolErrorCode.NO_DATA, f"Account '{args.account}' not found. Available: {', '.join(lookup.values())}")
        df = df[df["account"] == acc]
    if df.empty:
        raise ToolExecutionError(ToolErrorCode.NO_DATA, "No transactions in the requested range.")
    by = df.groupby("flow_class")["amount"].sum()
    inc, exp, ref, oth = (m(by.get(k, 0)) for k in ("income", "expense", "refund", "other_credit"))
    days = (pd.Timestamp(rng.end_date) - pd.Timestamp(rng.start_date)).days + 1
    exp_df, cr_df = df[df["flow_class"] == "expense"], df[df["type"] == "CREDIT"]
    data = SummaryOutput(
        date_range=rng, days_covered=days, total_income=inc, total_expenses=exp, total_refunds=ref, other_credits=oth,
        transfers_in=m(by.get("transfer_in", 0)), transfers_out=m(by.get("transfer_out", 0)),
        net_cash_flow=m(inc + ref + oth - exp), savings_rate_pct=pct(inc + ref + oth - exp, inc),
        transaction_count=len(df), expense_count=len(exp_df), income_count=int((df["flow_class"] == "income").sum()),
        average_transaction_amount=m(df["amount"].mean()), average_expense_amount=m(exp_df["amount"].mean() if len(exp_df) else 0),
        average_daily_expenditure=m(exp / days if days else 0),
        largest_expense=records(exp_df.nlargest(1, "amount"))[0] if len(exp_df) else None,
        largest_credit=records(cr_df.nlargest(1, "amount"))[0] if len(cr_df) else None,
        accounts=sorted(df["account"].unique().tolist()),
    )
    rows = [{"metric": k, "amount": v} for k, v in [("Income", inc), ("Expenses", exp), ("Refunds", ref),
                                                    ("Other credits", oth), ("Net cash flow", data.net_cash_flow)]]
    ds = ctx.add_dataset("get_transaction_summary", "Headline totals for the period", rows, ["metric", "amount"])
    return ToolResult(data, len(df), [ds], notes)


# =========================================================== 2. analyse_spending_by_category


class CategoryArgs(Strict):
    start_date: str | None = Field(description=DATE_DESC)
    end_date: str | None = Field(description=DATE_DESC)
    category: str | None = Field(description="Focus on one category (case-insensitive), or null for all categories")


class CategoryRow(BaseModel):
    category: str
    total_expenditure: float
    transaction_count: int
    percentage_of_expenditure: float | None
    percentage_of_income: float | None
    average_transaction: float


class MerchantShare(BaseModel):
    merchant: str
    total_expenditure: float
    transaction_count: int


class CategoryOutput(BaseModel):
    date_range: DateRange
    total_expenditure: float
    total_income: float
    focus_category: str | None
    categories: list[CategoryRow]
    top_merchants_in_focus_category: list[MerchantShare]


@register("analyse_spending_by_category",
          "Expenditure grouped by category for a date range with totals, transaction counts, share of total expenditure "
          "and share of income. Pass a category to focus on it (also returns its top merchants).",
          CategoryArgs, CategoryOutput)
def analyse_spending_by_category(args: CategoryArgs, ctx: ToolContext) -> ToolResult:
    df, rng, notes = _in_range(ctx, args.start_date, args.end_date)
    exp_all = df[df["flow_class"] == "expense"]
    total_exp = m(exp_all["amount"].sum())
    total_inc = m(df.loc[df["flow_class"] == "income", "amount"].sum())
    exp, focus = _match_category(exp_all, args.category, ctx) if args.category else (exp_all, None)
    if exp.empty:
        raise ToolExecutionError(ToolErrorCode.NO_DATA, "No expenditure found for the requested filters.")
    g = exp.groupby("category")["amount"].agg(["sum", "count", "mean"]).sort_values("sum", ascending=False)
    cats = [CategoryRow(category=c, total_expenditure=m(r["sum"]), transaction_count=int(r["count"]),
                        percentage_of_expenditure=pct(r["sum"], total_exp), percentage_of_income=pct(r["sum"], total_inc),
                        average_transaction=m(r["mean"])) for c, r in g.iterrows()]
    merchants: list[MerchantShare] = []
    datasets = [ctx.add_dataset("analyse_spending_by_category", f"Expenditure by category {rng.start_date}..{rng.end_date}",
                                [{"category": c.category, "amount": c.total_expenditure, "transactions": c.transaction_count,
                                  "percentage": c.percentage_of_expenditure} for c in cats],
                                ["category", "amount", "transactions", "percentage"])]
    if focus:
        mg = exp.groupby("merchant")["amount"].agg(["sum", "count"]).sort_values("sum", ascending=False).head(10)
        merchants = [MerchantShare(merchant=k, total_expenditure=m(r["sum"]), transaction_count=int(r["count"])) for k, r in mg.iterrows()]
        datasets.append(ctx.add_dataset("analyse_spending_by_category", f"Top merchants in {focus}",
                                        [{"merchant": x.merchant, "amount": x.total_expenditure, "transactions": x.transaction_count} for x in merchants],
                                        ["merchant", "amount", "transactions"]))
    data = CategoryOutput(date_range=rng, total_expenditure=total_exp, total_income=total_inc, focus_category=focus,
                          categories=cats, top_merchants_in_focus_category=merchants)
    return ToolResult(data, len(exp), datasets, notes)


# =========================================================== 3. analyse_spending_trend


class TrendArgs(Strict):
    start_date: str | None = Field(description=DATE_DESC)
    end_date: str | None = Field(description=DATE_DESC)
    interval: Literal["daily", "weekly", "monthly"] = Field(description="Aggregation interval")
    category: str | None = Field(description="Restrict expenditure to one category, or null for all")


class TrendPoint(BaseModel):
    period: str
    income: float
    expenditure: float
    net: float = Field(description="income + refunds + other credits - expenditure (transfers excluded)")
    expenditure_change_pct: float | None = Field(description="vs previous period; null when previous is zero")
    income_change_pct: float | None


class TrendOutput(BaseModel):
    date_range: DateRange
    interval: str
    category: str | None
    points: list[TrendPoint]
    points_truncated: bool
    average_expenditure_per_period: float
    average_income_per_period: float
    highest_expenditure_period: str | None
    lowest_expenditure_period: str | None
    expenditure_trend: Literal["increasing", "decreasing", "stable", "insufficient_data"]
    trend_slope_per_period: float | None


_FREQ = {"daily": "D", "weekly": "W-MON", "monthly": "MS"}


@register("analyse_spending_trend",
          "Time series of income, expenditure and net cash flow aggregated daily, weekly or monthly, with "
          "period-over-period % change and overall trend direction.",
          TrendArgs, TrendOutput)
def analyse_spending_trend(args: TrendArgs, ctx: ToolContext) -> ToolResult:
    df, rng, notes = _in_range(ctx, args.start_date, args.end_date)
    exp = df[df["flow_class"] == "expense"]
    focus = None
    if args.category:
        exp, focus = _match_category(exp, args.category, ctx)
    inc = df[df["flow_class"] == "income"]
    freq = _FREQ[args.interval]
    s, e = pd.Timestamp(rng.start_date), pd.Timestamp(rng.end_date)
    if args.interval == "weekly":
        idx = pd.date_range(s - pd.Timedelta(days=s.dayofweek), e, freq="W-MON")
    elif args.interval == "monthly":
        idx = pd.date_range(s.replace(day=1), e, freq="MS")
    else:
        idx = pd.date_range(s, e, freq="D")

    def bucket(frame: pd.DataFrame) -> pd.Series:
        if frame.empty:
            return pd.Series(0.0, index=idx)
        if args.interval == "weekly":
            keys = frame["date"] - pd.to_timedelta(frame["date"].dt.day_of_week, unit="D")
        elif args.interval == "monthly":
            keys = frame["date"].dt.to_period("M").dt.to_timestamp()
        else:
            keys = frame["date"]
        return frame.groupby(keys)["amount"].sum().reindex(idx, fill_value=0.0)

    e_s, i_s = bucket(exp), bucket(inc)
    o_s = bucket(df[df["flow_class"].isin(["refund", "other_credit"])]) if not focus else pd.Series(0.0, index=idx)
    fmt = "%Y-%m" if args.interval == "monthly" else "%Y-%m-%d"
    pts: list[TrendPoint] = []
    prev_e = prev_i = None
    for ts in idx:
        ev, iv = m(e_s[ts]), m(i_s[ts])
        pts.append(TrendPoint(period=ts.strftime(fmt) if args.interval != "weekly" else f"Wk {ts.strftime('%Y-%m-%d')}",
                              income=iv, expenditure=ev, net=m(iv + o_s[ts] - ev),
                              expenditure_change_pct=change_pct(ev, prev_e) if prev_e is not None else None,
                              income_change_pct=change_pct(iv, prev_i) if prev_i is not None else None))
        prev_e, prev_i = ev, iv
    truncated = len(pts) > 120
    shown = pts[-120:]
    trend, slope = "insufficient_data", None
    if len(pts) >= 3:
        y = np.array([p.expenditure for p in pts])
        slope = float(np.polyfit(np.arange(len(y)), y, 1)[0])
        rel = slope / (y.mean() or 1)
        trend = "increasing" if rel > 0.05 else "decreasing" if rel < -0.05 else "stable"
        slope = m(slope)
    hi = max(pts, key=lambda p: p.expenditure) if pts else None
    lo = min(pts, key=lambda p: p.expenditure) if pts else None
    data = TrendOutput(date_range=rng, interval=args.interval, category=focus, points=shown, points_truncated=truncated,
                       average_expenditure_per_period=m(np.mean([p.expenditure for p in pts])) if pts else 0.0,
                       average_income_per_period=m(np.mean([p.income for p in pts])) if pts else 0.0,
                       highest_expenditure_period=hi.period if hi else None, lowest_expenditure_period=lo.period if lo else None,
                       expenditure_trend=trend, trend_slope_per_period=slope)
    if truncated:
        notes.append("More than 120 periods; only the latest 120 returned in data (dataset contains all).")
    ds = ctx.add_dataset("analyse_spending_trend", f"{args.interval.title()} income vs expenditure",
                         [{"period": p.period, "income": p.income, "expenditure": p.expenditure, "net": p.net} for p in pts],
                         ["period", "income", "expenditure", "net"])
    return ToolResult(data, len(exp) + len(inc), [ds], notes)


# =========================================================== 4. compare_periods


class PeriodInput(Strict):
    label: str = Field(description="Human label, e.g. 'November 2026'")
    start_date: str = Field(description="Inclusive start, YYYY-MM-DD")
    end_date: str = Field(description="Inclusive end, YYYY-MM-DD")


class CompareArgs(Strict):
    period_1: PeriodInput = Field(description="The earlier / baseline period")
    period_2: PeriodInput = Field(description="The later / comparison period")
    category: str | None = Field(description="Restrict to one category, or null for all")


class PeriodTotals(BaseModel):
    label: str
    start_date: str
    end_date: str
    days: int
    expenses: float
    income: float
    refunds: float
    net_cash_flow: float
    expense_transactions: int
    average_daily_expenditure: float


class CategoryDelta(BaseModel):
    category: str
    period_1_amount: float
    period_2_amount: float
    difference: float
    change_pct: float | None


class CompareOutput(BaseModel):
    period_1: PeriodTotals
    period_2: PeriodTotals
    category: str | None
    expense_difference: float = Field(description="period_2 expenses - period_1 expenses (positive = spent more)")
    expense_change_pct: float | None
    income_difference: float
    income_change_pct: float | None
    category_comparison: list[CategoryDelta]
    biggest_increases: list[CategoryDelta]
    biggest_decreases: list[CategoryDelta]


@register("compare_periods",
          "Compare expenses and income between two date periods (e.g. two months). Returns totals, the difference "
          "(period_2 minus period_1), % change and a category-level comparison sorted by largest absolute change.",
          CompareArgs, CompareOutput)
def compare_periods(args: CompareArgs, ctx: ToolContext) -> ToolResult:
    totals, frames, notes = [], [], []
    for p in (args.period_1, args.period_2):
        df, rng, n = _in_range(ctx, p.start_date, p.end_date)
        notes += [f"{p.label}: {x}" for x in n]
        if args.category:
            exp, _ = _match_category(df[df["flow_class"] == "expense"], args.category, ctx)
        else:
            exp = df[df["flow_class"] == "expense"]
        days = (pd.Timestamp(rng.end_date) - pd.Timestamp(rng.start_date)).days + 1
        e_tot = m(exp["amount"].sum())
        inc, ref = (m(df.loc[df["flow_class"] == k, "amount"].sum()) for k in ("income", "refund"))
        oth = m(df.loc[df["flow_class"] == "other_credit", "amount"].sum())
        totals.append(PeriodTotals(label=p.label, start_date=rng.start_date, end_date=rng.end_date, days=days, expenses=e_tot,
                                   income=inc, refunds=ref, net_cash_flow=m(inc + ref + oth - e_tot),
                                   expense_transactions=len(exp), average_daily_expenditure=m(e_tot / days)))
        frames.append(exp)
    p1, p2 = totals
    c1 = frames[0].groupby("category")["amount"].sum()
    c2 = frames[1].groupby("category")["amount"].sum()
    deltas = [CategoryDelta(category=c, period_1_amount=m(c1.get(c, 0)), period_2_amount=m(c2.get(c, 0)),
                            difference=m(c2.get(c, 0) - c1.get(c, 0)), change_pct=change_pct(c2.get(c, 0), c1.get(c, 0)))
              for c in sorted(set(c1.index) | set(c2.index))]
    deltas.sort(key=lambda d: abs(d.difference), reverse=True)
    focus = args.category and (deltas[0].category if deltas else args.category)
    data = CompareOutput(period_1=p1, period_2=p2, category=focus or None,
                         expense_difference=m(p2.expenses - p1.expenses), expense_change_pct=change_pct(p2.expenses, p1.expenses),
                         income_difference=m(p2.income - p1.income), income_change_pct=change_pct(p2.income, p1.income),
                         category_comparison=deltas,
                         biggest_increases=[d for d in deltas if d.difference > 0][:3],
                         biggest_decreases=[d for d in sorted(deltas, key=lambda d: d.difference) if d.difference < 0][:3])
    ds1 = ctx.add_dataset("compare_periods", f"Category expenditure: {p1.label} vs {p2.label} (period_1={p1.label}, period_2={p2.label})",
                          [{"category": d.category, "period_1": d.period_1_amount, "period_2": d.period_2_amount, "difference": d.difference}
                           for d in deltas], ["category", "period_1", "period_2", "difference"],
                          {"period_1": p1.label, "period_2": p2.label, "difference": f"Change ({p2.label} − {p1.label})"})
    ds2 = ctx.add_dataset("compare_periods", f"Totals: {p1.label} vs {p2.label}",
                          [{"metric": "Expenses", "period_1": p1.expenses, "period_2": p2.expenses,
                            "difference": m(p2.expenses - p1.expenses), "increase_is": "bad"},
                           {"metric": "Income", "period_1": p1.income, "period_2": p2.income,
                            "difference": m(p2.income - p1.income), "increase_is": "good"},
                           {"metric": "Net cash flow", "period_1": p1.net_cash_flow, "period_2": p2.net_cash_flow,
                            "difference": m(p2.net_cash_flow - p1.net_cash_flow), "increase_is": "good"}],
                          ["metric", "period_1", "period_2", "difference", "increase_is"],
                          {"period_1": p1.label, "period_2": p2.label, "difference": f"Change ({p2.label} − {p1.label})",
                           "increase_is": "Increase is"})
    return ToolResult(data, len(frames[0]) + len(frames[1]), [ds1, ds2], notes)


# =========================================================== 5. find_top_merchants


class MerchantArgs(Strict):
    limit: int = Field(ge=1, le=50, description="Number of merchants to return (1-50)")
    start_date: str | None = Field(description=DATE_DESC)
    end_date: str | None = Field(description=DATE_DESC)
    category: str | None = Field(description="Restrict to one category, or null for all")


class MerchantRow(BaseModel):
    rank: int
    merchant: str
    total_expenditure: float
    transaction_count: int
    average_transaction: float
    share_of_expenditure_pct: float | None
    primary_category: str
    first_date: str
    last_date: str


class MerchantOutput(BaseModel):
    date_range: DateRange
    category: str | None
    total_expenditure: float
    merchant_count: int
    merchants: list[MerchantRow]


@register("find_top_merchants",
          "Rank merchants by total expenditure for a date range (optionally within a category) with transaction "
          "counts, average transaction amount and share of spending.",
          MerchantArgs, MerchantOutput)
def find_top_merchants(args: MerchantArgs, ctx: ToolContext) -> ToolResult:
    df, rng, notes = _in_range(ctx, args.start_date, args.end_date)
    exp = df[df["flow_class"] == "expense"]
    focus = None
    if args.category:
        exp, focus = _match_category(exp, args.category, ctx)
    if exp.empty:
        raise ToolExecutionError(ToolErrorCode.NO_DATA, "No expenditure found for the requested filters.")
    total = exp["amount"].sum()
    rows: list[MerchantRow] = []
    grouped = exp.groupby("merchant_key")
    agg = grouped["amount"].agg(["sum", "count", "mean"]).sort_values("sum", ascending=False).head(args.limit)
    for rank, (key, r) in enumerate(agg.iterrows(), start=1):
        g = grouped.get_group(key)
        rows.append(MerchantRow(rank=rank, merchant=g["merchant"].mode().iat[0], total_expenditure=m(r["sum"]),
                                transaction_count=int(r["count"]), average_transaction=m(r["mean"]),
                                share_of_expenditure_pct=pct(r["sum"], total), primary_category=g["category"].mode().iat[0],
                                first_date=g["date"].min().date().isoformat(), last_date=g["date"].max().date().isoformat()))
    data = MerchantOutput(date_range=rng, category=focus, total_expenditure=m(total), merchant_count=int(exp["merchant_key"].nunique()),
                          merchants=rows)
    ds = ctx.add_dataset("find_top_merchants", f"Top {len(rows)} merchants by expenditure",
                         [{"merchant": r.merchant, "amount": r.total_expenditure, "transactions": r.transaction_count,
                           "average": r.average_transaction} for r in rows], ["merchant", "amount", "transactions", "average"])
    return ToolResult(data, len(exp), [ds], notes)


# =========================================================== 6. detect_unusual_transactions


class UnusualArgs(Strict):
    start_date: str | None = Field(description=DATE_DESC)
    end_date: str | None = Field(description=DATE_DESC)
    category: str | None = Field(description="Restrict to one category, or null for all")
    sensitivity: Literal["low", "medium", "high"] = Field(description="Detection sensitivity; medium is a good default")


class UnusualReason(BaseModel):
    method: Literal["iqr", "z_score", "merchant_deviation"]
    detail: str
    threshold: float
    observed: float


class FlaggedTransaction(BaseModel):
    transaction: TransactionRecord
    severity: Literal["low", "medium", "high"]
    reasons: list[UnusualReason]


class UnusualOutput(BaseModel):
    date_range: DateRange
    expenses_analysed: int
    q1: float
    q3: float
    iqr_upper_fence: float
    mean_expense: float
    std_expense: float
    z_threshold: float
    flagged_count: int
    flagged: list[FlaggedTransaction]
    disclaimer: str


_SENS = {"low": (3.0, 3.0, 3.0), "medium": (2.5, 1.5, 2.0), "high": (2.0, 1.0, 1.6)}  # z, iqr k, merchant ratio


@register("detect_unusual_transactions",
          "Flag statistically unusual expenses using the interquartile range, z-scores and deviations from each "
          "merchant's typical amount. Returns reasons, thresholds and a severity. These are statistical outliers, not fraud.",
          UnusualArgs, UnusualOutput)
def detect_unusual_transactions(args: UnusualArgs, ctx: ToolContext) -> ToolResult:
    df, rng, notes = _in_range(ctx, args.start_date, args.end_date)
    exp = df[df["flow_class"] == "expense"]
    if args.category:
        exp, _ = _match_category(exp, args.category, ctx)
    if len(exp) < 5:
        raise ToolExecutionError(ToolErrorCode.NO_DATA, f"At least 5 expenses are needed for outlier detection (found {len(exp)}).")
    z_t, k, ratio_t = _SENS[args.sensitivity]
    amounts = exp["amount"]
    q1, q3 = float(amounts.quantile(0.25)), float(amounts.quantile(0.75))
    iqr = q3 - q1
    fence, extreme = q3 + k * iqr, q3 + 3 * iqr
    mean, std = float(amounts.mean()), float(amounts.std(ddof=0))
    med_by_merchant = exp.groupby("merchant_key")["amount"].median()
    cnt_by_merchant = exp.groupby("merchant_key")["amount"].count()
    flagged: list[FlaggedTransaction] = []
    for r in exp.itertuples():
        reasons: list[UnusualReason] = []
        score = 0
        if iqr > 0 and r.amount > fence:
            reasons.append(UnusualReason(method="iqr", detail=f"Amount above Q3 + {k}×IQR", threshold=m(fence), observed=m(r.amount)))
            score += 2 if r.amount > extreme else 1
        z = (r.amount - mean) / std if std > 0 else 0.0
        if z > z_t:
            reasons.append(UnusualReason(method="z_score", detail=f"z-score {z:.2f} exceeds {z_t}", threshold=z_t, observed=round(z, 2)))
            score += 2 if z > z_t + 1 else 1
        if cnt_by_merchant[r.merchant_key] >= 3:
            med = float(med_by_merchant[r.merchant_key])
            if med > 0 and r.amount / med >= ratio_t:
                ratio = r.amount / med
                reasons.append(UnusualReason(method="merchant_deviation",
                                             detail=f"{ratio:.1f}× the usual amount at {r.merchant} (median {m(med)})",
                                             threshold=m(med * ratio_t), observed=m(r.amount)))
                score += 2 if ratio >= ratio_t * 2 else 1
        if reasons:
            sev = "high" if score >= 4 else "medium" if score >= 2 else "low"
            flagged.append(FlaggedTransaction(transaction=records(exp.loc[[r.Index]])[0], severity=sev, reasons=reasons))
    order = {"high": 0, "medium": 1, "low": 2}
    flagged.sort(key=lambda f: (order[f.severity], -f.transaction.amount))
    flagged = flagged[:30]
    data = UnusualOutput(date_range=rng, expenses_analysed=len(exp), q1=m(q1), q3=m(q3), iqr_upper_fence=m(fence),
                         mean_expense=m(mean), std_expense=m(std), z_threshold=z_t, flagged_count=len(flagged), flagged=flagged,
                         disclaimer="Statistical outliers only — unusual does not mean fraudulent or incorrect.")
    ds = ctx.add_dataset("detect_unusual_transactions", "Flagged unusual expenses",
                         [{"date": f.transaction.date, "merchant": f.transaction.merchant, "description": f.transaction.description,
                           "category": f.transaction.category, "amount": f.transaction.amount, "severity": f.severity,
                           "reasons": "; ".join(x.detail for x in f.reasons)} for f in flagged],
                         ["date", "merchant", "description", "category", "amount", "severity", "reasons"])
    return ToolResult(data, len(exp), [ds], notes)


# =========================================================== 7. detect_recurring_payments


class RecurringArgs(Strict):
    start_date: str | None = Field(description=DATE_DESC)
    end_date: str | None = Field(description=DATE_DESC)
    min_occurrences: int | None = Field(ge=2, le=24, description="Minimum occurrences to consider (2-24), null for default 3")


class RecurringPayment(BaseModel):
    merchant: str
    category: str
    frequency: Literal["weekly", "biweekly", "monthly", "quarterly", "yearly"]
    occurrences: int
    average_amount: float
    amount_variation_pct: float
    median_interval_days: float
    first_date: str
    last_date: str
    next_expected_date: str
    estimated_monthly_cost: float
    likely_subscription: bool
    confidence: Literal["high", "medium", "low"]
    confidence_score: float


class RecurringOutput(BaseModel):
    date_range: DateRange
    recurring_count: int
    total_estimated_monthly_cost: float
    subscriptions_estimated_monthly_cost: float
    recurring: list[RecurringPayment]


_FREQS = [("weekly", 5, 9, 7), ("biweekly", 12, 17, 14), ("monthly", 25, 35, 30.44), ("quarterly", 80, 100, 91.3), ("yearly", 350, 380, 365.25)]
_SUBSCRIPTION_HINT = ("subscription", "netflix", "spotify", "prime", "hotstar", "disney", "youtube", "icloud", "google one",
                      "apple", "chatgpt", "openai", "gym", "membership", "adobe", "microsoft")


@register("detect_recurring_payments",
          "Identify recurring payments (subscriptions, bills, EMIs) by grouping similar merchants, checking interval "
          "regularity and amount similarity. Returns frequency, estimated monthly cost and a confidence indicator.",
          RecurringArgs, RecurringOutput)
def detect_recurring_payments(args: RecurringArgs, ctx: ToolContext) -> ToolResult:
    df, rng, notes = _in_range(ctx, args.start_date, args.end_date)
    exp = df[df["flow_class"] == "expense"]
    min_occ = args.min_occurrences or 3
    found: list[RecurringPayment] = []
    for key, g in exp.groupby("merchant_key"):
        g = g.sort_values("date")
        days = g["date"].drop_duplicates()
        if len(days) < min_occ:
            continue
        intervals = days.diff().dt.days.dropna().to_numpy(dtype=float)
        if len(intervals) == 0:
            continue
        med = float(np.median(intervals))
        freq = next(((name, period) for name, lo, hi, period in _FREQS if lo <= med <= hi), None)
        if freq is None:
            continue
        amounts = g.groupby(g["date"])["amount"].sum().to_numpy(dtype=float)
        avg = float(amounts.mean())
        cv = float(amounts.std(ddof=0) / avg) if avg else 1.0
        interval_reg = 1 - min(1.0, float(np.std(intervals)) / med) if med else 0.0
        amount_sim = 1 - min(1.0, cv / 0.5)
        volume = min(1.0, len(days) / 6)
        score = round(0.45 * interval_reg + 0.35 * amount_sim + 0.20 * volume, 3)
        if score < 0.4:
            continue
        merchant = g["merchant"].mode().iat[0]
        category = g["category"].mode().iat[0]
        text = f"{merchant} {category} {' '.join(g['description'].head(3))}".lower()
        likely_sub = category.lower() in ("subscriptions", "subscription", "entertainment") or any(h in text for h in _SUBSCRIPTION_HINT)
        last = days.iloc[-1]
        found.append(RecurringPayment(
            merchant=merchant, category=category, frequency=freq[0], occurrences=len(days), average_amount=m(avg),
            amount_variation_pct=round(cv * 100, 2), median_interval_days=round(med, 1),
            first_date=days.iloc[0].date().isoformat(), last_date=last.date().isoformat(),
            next_expected_date=(last + pd.Timedelta(days=round(med))).date().isoformat(),
            estimated_monthly_cost=m(avg * 30.44 / freq[1]), likely_subscription=bool(likely_sub),
            confidence="high" if score >= 0.75 else "medium" if score >= 0.55 else "low", confidence_score=score))
    found.sort(key=lambda r: (-r.confidence_score, -r.estimated_monthly_cost))
    data = RecurringOutput(date_range=rng, recurring_count=len(found),
                           total_estimated_monthly_cost=m(sum(r.estimated_monthly_cost for r in found)),
                           subscriptions_estimated_monthly_cost=m(sum(r.estimated_monthly_cost for r in found if r.likely_subscription)),
                           recurring=found)
    if (pd.Timestamp(rng.end_date) - pd.Timestamp(rng.start_date)).days < 60:
        notes.append("Less than ~2 months of data; monthly recurring payments may be under-detected.")
    ds = ctx.add_dataset("detect_recurring_payments", "Detected recurring payments",
                         [{"merchant": r.merchant, "frequency": r.frequency, "average_amount": r.average_amount,
                           "monthly_cost": r.estimated_monthly_cost, "occurrences": r.occurrences, "confidence": r.confidence,
                           "subscription": r.likely_subscription, "next_expected": r.next_expected_date} for r in found],
                         ["merchant", "frequency", "average_amount", "monthly_cost", "occurrences", "confidence", "subscription", "next_expected"])
    return ToolResult(data, len(exp), [ds], notes)


# =========================================================== 8. analyse_spending_by_day


class DayArgs(Strict):
    start_date: str | None = Field(description=DATE_DESC)
    end_date: str | None = Field(description=DATE_DESC)
    category: str | None = Field(description="Restrict to one category, or null for all")


class DayRow(BaseModel):
    day: str
    total_expenditure: float
    transaction_count: int
    days_in_range: int
    average_per_day: float
    average_transaction: float


class DayOutput(BaseModel):
    date_range: DateRange
    weekday_total: float
    weekend_total: float
    weekday_days: int
    weekend_days: int
    weekday_average_per_day: float
    weekend_average_per_day: float
    weekend_vs_weekday_pct: float | None = Field(description="% by which weekend average daily spend exceeds weekday (negative = lower)")
    weekend_share_of_expenditure_pct: float | None
    highest_spending_day: str | None
    by_day_of_week: list[DayRow]


_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@register("analyse_spending_by_day",
          "Compare weekday vs weekend expenditure (totals and average per calendar day) and break spending down by day of week.",
          DayArgs, DayOutput)
def analyse_spending_by_day(args: DayArgs, ctx: ToolContext) -> ToolResult:
    df, rng, notes = _in_range(ctx, args.start_date, args.end_date)
    exp = df[df["flow_class"] == "expense"]
    if args.category:
        exp, _ = _match_category(exp, args.category, ctx)
    cal = pd.date_range(rng.start_date, rng.end_date, freq="D")
    day_counts = pd.Series(cal.day_name()).value_counts()
    rows: list[DayRow] = []
    for d in _DAYS:
        sub = exp[exp["weekday"] == d]
        n_days = int(day_counts.get(d, 0))
        tot = m(sub["amount"].sum())
        rows.append(DayRow(day=d, total_expenditure=tot, transaction_count=len(sub), days_in_range=n_days,
                           average_per_day=m(tot / n_days) if n_days else 0.0,
                           average_transaction=m(sub["amount"].mean()) if len(sub) else 0.0))
    wd_tot = m(sum(r.total_expenditure for r in rows[:5]))
    we_tot = m(sum(r.total_expenditure for r in rows[5:]))
    wd_days = sum(r.days_in_range for r in rows[:5])
    we_days = sum(r.days_in_range for r in rows[5:])
    wd_avg = m(wd_tot / wd_days) if wd_days else 0.0
    we_avg = m(we_tot / we_days) if we_days else 0.0
    top = max(rows, key=lambda r: r.average_per_day)
    data = DayOutput(date_range=rng, weekday_total=wd_tot, weekend_total=we_tot, weekday_days=wd_days, weekend_days=we_days,
                     weekday_average_per_day=wd_avg, weekend_average_per_day=we_avg,
                     weekend_vs_weekday_pct=change_pct(we_avg, wd_avg), weekend_share_of_expenditure_pct=pct(we_tot, wd_tot + we_tot),
                     highest_spending_day=top.day if top.total_expenditure > 0 else None, by_day_of_week=rows)
    ds1 = ctx.add_dataset("analyse_spending_by_day", "Spending by day of week",
                          [{"day": r.day[:3], "total": r.total_expenditure, "average_per_day": r.average_per_day,
                            "transactions": r.transaction_count} for r in rows], ["day", "total", "average_per_day", "transactions"])
    ds2 = ctx.add_dataset("analyse_spending_by_day", "Weekday vs weekend",
                          [{"segment": "Weekday", "total": wd_tot, "average_per_day": wd_avg},
                           {"segment": "Weekend", "total": we_tot, "average_per_day": we_avg}], ["segment", "total", "average_per_day"])
    return ToolResult(data, len(exp), [ds1, ds2], notes)


# =========================================================== 9. search_transactions


class SearchArgs(Strict):
    keyword: str | None = Field(description="Case-insensitive text matched against description and merchant, or null")
    merchant: str | None = Field(description="Case-insensitive merchant name substring, or null")
    category: str | None = Field(description="Exact category (case-insensitive), or null")
    min_amount: float | None = Field(description="Minimum amount (inclusive), or null")
    max_amount: float | None = Field(description="Maximum amount (inclusive), or null")
    start_date: str | None = Field(description=DATE_DESC)
    end_date: str | None = Field(description=DATE_DESC)
    transaction_type: Literal["DEBIT", "CREDIT"] | None = Field(description="DEBIT (money out), CREDIT (money in) or null for both")
    sort_by: Literal["date", "amount"] = Field(description="Sort field")
    sort_order: Literal["asc", "desc"] = Field(description="Sort direction")
    limit: int = Field(ge=1, le=100, description="Max transactions to return (1-100)")


class SearchOutput(BaseModel):
    date_range: DateRange
    total_matches: int
    total_amount_debit: float
    total_amount_credit: float
    returned: int
    transactions: list[TransactionRecord]


@register("search_transactions",
          "Search and list individual transactions by keyword, merchant, category, amount range, date range and type. "
          "Sort by amount desc to find the largest transactions.",
          SearchArgs, SearchOutput)
def search_transactions(args: SearchArgs, ctx: ToolContext) -> ToolResult:
    df, rng, notes = _in_range(ctx, args.start_date, args.end_date)
    if args.keyword:
        kw = args.keyword.lower()
        df = df[df["description"].str.lower().str.contains(kw, regex=False) | df["merchant"].str.lower().str.contains(kw, regex=False)]
    if args.merchant:
        df = df[df["merchant"].str.lower().str.contains(args.merchant.lower(), regex=False)]
    if args.category:
        df, _ = _match_category(df, args.category, ctx)
    if args.min_amount is not None:
        df = df[df["amount"] >= args.min_amount]
    if args.max_amount is not None:
        df = df[df["amount"] <= args.max_amount]
    if args.min_amount is not None and args.max_amount is not None and args.min_amount > args.max_amount:
        raise ToolExecutionError(ToolErrorCode.INVALID_ARGUMENTS, "min_amount is greater than max_amount.")
    if args.transaction_type:
        df = df[df["type"] == args.transaction_type]
    df = df.sort_values(args.sort_by, ascending=args.sort_order == "asc")
    top = df.head(args.limit)
    recs = records(top)
    data = SearchOutput(date_range=rng, total_matches=len(df), total_amount_debit=m(df.loc[df["type"] == "DEBIT", "amount"].sum()),
                        total_amount_credit=m(df.loc[df["type"] == "CREDIT", "amount"].sum()), returned=len(recs), transactions=recs)
    ds = ctx.add_dataset("search_transactions", "Matching transactions",
                         [{"date": r.date, "description": r.description, "merchant": r.merchant, "category": r.category,
                           "amount": r.amount, "type": r.type} for r in recs],
                         ["date", "description", "merchant", "category", "amount", "type"])
    return ToolResult(data, len(df), [ds], notes)


# =========================================================== 11. get_available_categories


class NoArgs(Strict):
    pass


class CategoryInfo(BaseModel):
    category: str
    transaction_count: int
    total_debit: float
    total_credit: float
    inferred_count: int


class CategoriesOutput(BaseModel):
    category_count: int
    categories: list[CategoryInfo]


@register("get_available_categories",
          "List the categories present in the uploaded data with transaction counts and debit/credit totals. "
          "Use to resolve category names before filtering.",
          NoArgs, CategoriesOutput)
def get_available_categories(args: NoArgs, ctx: ToolContext) -> ToolResult:
    df = ctx.require_data()
    out = []
    for c, g in df.groupby("category"):
        out.append(CategoryInfo(category=c, transaction_count=len(g), total_debit=m(g.loc[g["type"] == "DEBIT", "amount"].sum()),
                                total_credit=m(g.loc[g["type"] == "CREDIT", "amount"].sum()), inferred_count=int(g["category_inferred"].sum())))
    out.sort(key=lambda c: -c.total_debit)
    return ToolResult(CategoriesOutput(category_count=len(out), categories=out), len(df))


# =========================================================== 12. get_available_date_range


class DateRangeOutput(BaseModel):
    earliest_date: str
    latest_date: str
    days_covered: int
    transaction_count: int
    months_available: list[str]
    complete_months: list[str]
    weeks_covered: int
    accounts: list[str]
    recommended_intervals: list[Literal["daily", "weekly", "monthly"]]


@register("get_available_date_range",
          "Return the earliest and latest transaction dates, the months available (and which are complete), accounts "
          "and suitable aggregation intervals. Call this to resolve relative dates like 'this month' or 'last month'.",
          NoArgs, DateRangeOutput)
def get_available_date_range(args: NoArgs, ctx: ToolContext) -> ToolResult:
    df = ctx.require_data()
    s, e = ctx.data_start, ctx.data_end
    days = (e - s).days + 1
    months = sorted(df["month"].unique().tolist())
    complete = []
    for mo in months:
        p = pd.Period(mo, freq="M")
        if p.start_time.date() >= s and p.end_time.date() <= e:
            complete.append(mo)
    intervals: list = ["daily"] if days <= 92 else []
    if days >= 14:
        intervals.append("weekly")
    if len(months) >= 2:
        intervals.append("monthly")
    data = DateRangeOutput(earliest_date=s.isoformat(), latest_date=e.isoformat(), days_covered=days, transaction_count=len(df),
                           months_available=months, complete_months=complete, weeks_covered=max(1, days // 7),
                           accounts=sorted(df["account"].unique().tolist()), recommended_intervals=intervals or ["daily"])
    return ToolResult(data, len(df))
