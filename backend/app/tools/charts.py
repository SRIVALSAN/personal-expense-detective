"""Tool 10: generate_chart — builds a validated Recharts spec from a dataset produced by another tool.

The model supplies only configuration (type, axes, series keys, dataset reference). It can never supply values:
every data point comes from a Dataset registered by an analytical tool earlier in the same request.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ..schemas import ChartSpec, ChartType, SeriesSpec, ToolErrorCode
from .base import StrictArgs, ToolContext, ToolExecutionError, ToolResult, register


class SeriesInput(StrictArgs):
    name: str = Field(description="Legend label")
    data_key: str = Field(description="Numeric column of the dataset to plot")


class ChartArgs(StrictArgs):
    chart_type: Literal["bar", "line", "pie", "donut", "area", "scatter"]
    title: str
    description: str = Field(description="One sentence explaining what the chart shows")
    dataset_ref: str = Field(description="dataset_id from metadata.datasets of an earlier tool result in this conversation turn")
    x_axis: str = Field(description="Dataset column for the x-axis (category/label column for pie and donut)")
    y_axis: str | None = Field(description="Y-axis label (for scatter: the numeric y column); null to derive from series")
    series: list[SeriesInput] = Field(description="One or more numeric series. Pie/donut must have exactly one.")
    group_by: str | None = Field(description="Optional column to pivot long data into one series per distinct value; "
                                             "when set, series must contain exactly one entry whose data_key is the value column")
    stacked: bool = Field(description="Stack bar/area series")
    sort: Literal["none", "asc", "desc"] = Field(description="Sort rows by the first series value")
    max_points: int | None = Field(ge=2, le=200, description="Keep only the first N rows after sorting, or null for all")
    color_mode: Literal["categorical", "change_direction"] = Field(
        description="categorical = one fixed colour per series. change_direction = colour each bar by whether it "
                    "changed favourably (green) or unfavourably (red); use for period comparisons (bar charts only).")
    change_key: str | None = Field(
        description="change_direction only: numeric column whose sign gives the direction of change, e.g. 'difference'")
    increase_is: Literal["good", "bad", "per_row"] | None = Field(
        description="change_direction only: 'bad' when an increase is unfavourable (spending, expenses), 'good' when it "
                    "is favourable (income, savings, net cash flow), 'per_row' when the dataset has an 'increase_is' "
                    "column giving good/bad for each row (mixed metrics such as income vs expenses)")


class ChartOutput(BaseModel):
    chart: ChartSpec
    points: int
    dataset_ref: str


STATUS_GOOD, STATUS_BAD, NEUTRAL = "#0aac23", "#dc3c3d", "#9aa3ae"

# Validated categorical palette (fixed order, CVD-checked) — never cycled past 8; extra series should be folded.
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]


def _is_number(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


@register("generate_chart",
          "Create a chart (bar, line, pie, donut, area, scatter) from a dataset returned by an earlier tool call. "
          "Reference the dataset by dataset_id and name its columns; never supply data values yourself. Returns a "
          "chart_id to include in the final response.",
          ChartArgs, ChartOutput)
def generate_chart(args: ChartArgs, ctx: ToolContext) -> ToolResult:
    ds = ctx.datasets.get(args.dataset_ref)
    if ds is None:
        known = ", ".join(f"{d.dataset_id} ({d.description})" for d in ctx.datasets.values()) or "none yet — call an analysis tool first"
        raise ToolExecutionError(ToolErrorCode.DATASET_NOT_FOUND, f"Dataset '{args.dataset_ref}' does not exist. Available: {known}")
    if not ds.rows:
        raise ToolExecutionError(ToolErrorCode.NO_DATA, f"Dataset '{ds.dataset_id}' is empty; nothing to chart.")
    if args.x_axis not in ds.columns:
        raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG, f"x_axis '{args.x_axis}' is not a column of {ds.dataset_id}: {ds.columns}")
    if not args.series:
        raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG, "At least one series is required.")

    rows = [dict(r) for r in ds.rows]
    columns = list(ds.columns)
    series = list(args.series)

    if args.group_by:  # pivot long -> wide using only existing values
        if args.group_by not in columns or len(series) != 1 or series[0].data_key not in columns:
            raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG,
                                     "group_by needs an existing column and exactly one series whose data_key is an existing value column.")
        value_key = series[0].data_key
        groups: list[str] = []
        wide: dict[object, dict] = {}
        for r in rows:
            g = str(r[args.group_by])
            if g not in groups:
                groups.append(g)
            wide.setdefault(r[args.x_axis], {args.x_axis: r[args.x_axis]})[g] = r[value_key]
        rows = [{**{g: 0 for g in groups}, **v} for v in wide.values()]
        columns = [args.x_axis, *groups]
        series = [SeriesInput(name=g, data_key=g) for g in groups[:12]]

    for s in series:
        if s.data_key not in columns:
            raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG, f"Series data_key '{s.data_key}' is not a column of {ds.dataset_id}: {columns}")
        if not all(_is_number(r.get(s.data_key)) or r.get(s.data_key) is None for r in rows):
            raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG, f"Series '{s.data_key}' is not numeric.")
    ctype = ChartType(args.chart_type)
    if ctype in (ChartType.pie, ChartType.donut):
        if len(series) != 1:
            raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG, "Pie/donut charts need exactly one series.")
        if any((r.get(series[0].data_key) or 0) < 0 for r in rows):
            raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG, "Pie/donut charts cannot show negative values.")
    if ctype == ChartType.scatter:
        if not all(_is_number(r.get(args.x_axis)) for r in rows):
            raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG, "Scatter charts need a numeric x_axis column.")

    if args.sort != "none":
        key = series[0].data_key
        rows.sort(key=lambda r: r.get(key) or 0, reverse=args.sort == "desc")
    if args.max_points:
        rows = rows[: args.max_points]

    baseline: str | None = None
    if args.color_mode == "change_direction":
        if ctype != ChartType.bar:
            raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG, "color_mode 'change_direction' is only supported for bar charts.")
        if not args.change_key or args.change_key not in columns or not all(_is_number(r.get(args.change_key)) for r in rows):
            raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG,
                                     f"change_direction needs change_key set to a numeric column of {ds.dataset_id}: {columns}")
        if args.increase_is is None:
            raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG, "change_direction needs increase_is ('good', 'bad' or 'per_row').")
        if args.increase_is == "per_row" and (
                "increase_is" not in columns or any(r.get("increase_is") not in ("good", "bad") for r in rows)):
            raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG,
                                     "increase_is 'per_row' needs an 'increase_is' column with good/bad values in the dataset.")
        if len(series) > 1:
            baseline = series[0].data_key  # first series = the period compared against, drawn neutral
    elif args.change_key or args.increase_is:
        raise ToolExecutionError(ToolErrorCode.INVALID_CHART_CONFIG, "change_key/increase_is are only used with color_mode 'change_direction'.")

    derived = ds
    if args.group_by or args.sort != "none" or args.max_points:
        derived = ctx.add_dataset("generate_chart", f"Chart view of {ds.dataset_id}", rows, columns, ds.column_labels)

    chart = ChartSpec(
        chart_id=ctx.next_chart_id(), chart_type=ctype, title=args.title, description=args.description,
        dataset_ref=derived.dataset_id, x_axis=args.x_axis, y_axis=args.y_axis,
        # Colours always come from the validated palette in fixed series order — never from the model.
        series=[SeriesSpec(name=s.name, data_key=s.data_key,
                           color=NEUTRAL if s.data_key == baseline else
                           (None if args.color_mode == "change_direction" else PALETTE[i % len(PALETTE)]))
                for i, s in enumerate(series)],
        stacked=args.stacked, unit=ctx.currency, color_mode=args.color_mode,
        change_key=args.change_key, increase_is=args.increase_is, baseline_series=baseline,
    )
    ctx.charts[chart.chart_id] = chart
    return ToolResult(ChartOutput(chart=chart, points=len(rows), dataset_ref=derived.dataset_id), len(rows))
