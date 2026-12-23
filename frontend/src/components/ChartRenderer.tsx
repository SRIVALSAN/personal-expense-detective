import { useMemo, useState } from "react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart,
  ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis,
} from "recharts";
import { BarChart3, Table2 } from "lucide-react";
import type { RenderableChart } from "../types";
import { cell, label, money, num } from "../format";

// Validated categorical palette, fixed order (never cycled; >8 slices fold into "Other").
export const PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
const AXIS = { fontSize: 11, fill: "#666666" };
// Legend text uses the text ink; the coloured icon carries identity.
const legendText = (value: string) => <span style={{ color: "#444" }}>{value}</span>;
const GRID = "#eceff3";
// Status colours (reserved for favourable/unfavourable meaning, always paired with a text key).
const GOOD = "#0aac23";
const BAD = "#dc3c3d";
const NEUTRAL = "#9aa3ae";

type Row = Record<string, string | number | boolean | null>;

/** Favourable/unfavourable colour for one row, from the sign of the change and whether an increase is good. */
function directionColor(row: Row, spec: RenderableChart["spec"]): string {
  const change = Number(row[spec.change_key ?? ""] ?? 0);
  if (!change) return NEUTRAL;
  const increaseIs = spec.increase_is === "per_row" ? row.increase_is : spec.increase_is;
  const favourable = (change > 0) === (increaseIs === "good");
  return favourable ? GOOD : BAD;
}

function DirectionKey({ spec }: { spec: RenderableChart["spec"] }) {
  const baseline = spec.series.find((s) => s.data_key === spec.baseline_series);
  const compared = spec.series.filter((s) => s.data_key !== spec.baseline_series).map((s) => s.name).join(", ");
  const sw = (color: string) => <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: color }} />;
  const mixed = spec.increase_is === "per_row";
  const up = mixed ? "favourable change" : spec.increase_is === "good" ? "▲ higher (better)" : "▲ higher (worse)";
  const down = mixed ? "unfavourable change" : spec.increase_is === "good" ? "▼ lower (worse)" : "▼ lower (better)";
  return (
    <div className="mt-1 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-xs text-slate-600">
      {baseline && <span className="inline-flex items-center gap-1.5">{sw(NEUTRAL)}{baseline.name} (baseline; {compared} grey = no change)</span>}
      {!baseline && <span className="inline-flex items-center gap-1.5">{sw(NEUTRAL)}no change</span>}
      {mixed ? (
        <>
          <span className="inline-flex items-center gap-1.5">{sw(GOOD)}{compared}: {up}</span>
          <span className="inline-flex items-center gap-1.5">{sw(BAD)}{compared}: {down}</span>
        </>
      ) : (
        <>
          <span className="inline-flex items-center gap-1.5">{sw(spec.increase_is === "good" ? GOOD : BAD)}{compared}: {up}</span>
          <span className="inline-flex items-center gap-1.5">{sw(spec.increase_is === "good" ? BAD : GOOD)}{compared}: {down}</span>
        </>
      )}
    </div>
  );
}

/** Renders a chart purely from a validated spec + dataset. No executable content from the LLM is ever used. */
export default function ChartRenderer({ chart, height = 280 }: { chart: RenderableChart; height?: number }) {
  const { spec, dataset } = chart;
  const [showTable, setShowTable] = useState(false);
  const isMoney = (key: string) => /amount|total|average|cost|expenditure|income|net|period_\d|difference/i.test(key);
  const fmt = (v: unknown, key = "") => (typeof v === "number" ? (isMoney(key) || spec.unit ? money(v) : num(v)) : String(v ?? ""));
  const tick = (v: unknown) => (typeof v === "number" ? money(v, true) : String(v));
  const colors = spec.series.map((s, i) => s.color ?? PALETTE[i % PALETTE.length]);

  const pieRows = useMemo(() => {
    if (spec.chart_type !== "pie" && spec.chart_type !== "donut") return [];
    const key = spec.series[0]?.data_key;
    const rows = [...dataset.rows]
      .map((r) => ({ name: String(r[spec.x_axis]), value: Number(r[key] ?? 0) }))
      .filter((r) => r.value > 0)
      .sort((a, b) => b.value - a.value);
    if (rows.length <= 8) return rows;
    const other = rows.slice(7).reduce((s, r) => s + r.value, 0);
    return [...rows.slice(0, 7), { name: "Other", value: Math.round(other * 100) / 100 }];
  }, [spec, dataset]);

  const margin = { top: 8, right: 12, left: 4, bottom: 4 };
  const byDirection = spec.chart_type === "bar" && spec.color_mode === "change_direction";
  const showLegend = spec.series.length >= 2 && !byDirection;
  const xLabelsLong = dataset.rows.length > 6 && dataset.rows.some((r) => String(r[spec.x_axis]).length > 8);

  const cartesianCommon = (
    <>
      <CartesianGrid stroke={GRID} vertical={false} />
      <XAxis dataKey={spec.x_axis} tick={AXIS} tickLine={false} axisLine={{ stroke: "#d0d5dc" }}
        angle={xLabelsLong ? -30 : 0} textAnchor={xLabelsLong ? "end" : "middle"} height={xLabelsLong ? 70 : 30} interval={dataset.rows.length <= 15 ? 0 : "preserveStartEnd"} minTickGap={8} />
      <YAxis tick={AXIS} tickLine={false} axisLine={false} tickFormatter={tick} width={64} />
      <Tooltip formatter={(v, n, item) => [fmt(v, String(item?.dataKey ?? "")), n]} contentStyle={{ borderRadius: 8, fontSize: 12 }} />
      {showLegend && <Legend wrapperStyle={{ fontSize: 12 }} iconType="circle" formatter={legendText} />}
    </>
  );

  let body: JSX.Element;
  switch (spec.chart_type) {
    case "bar":
      body = (
        <BarChart data={dataset.rows} margin={margin} barCategoryGap="20%" barGap={2}>
          {cartesianCommon}
          {spec.series.map((s, i) => (
            <Bar key={s.data_key} dataKey={s.data_key} name={s.name} fill={byDirection && s.data_key !== spec.baseline_series ? NEUTRAL : colors[i]}
              radius={spec.stacked ? 0 : [4, 4, 0, 0]} stackId={spec.stacked ? "a" : undefined} maxBarSize={44}>
              {byDirection && s.data_key !== spec.baseline_series &&
                dataset.rows.map((r, j) => <Cell key={j} fill={directionColor(r, spec)} />)}
            </Bar>
          ))}
        </BarChart>
      );
      break;
    case "line":
      body = (
        <LineChart data={dataset.rows} margin={margin}>
          {cartesianCommon}
          {spec.series.map((s, i) => (
            <Line key={s.data_key} type="monotone" dataKey={s.data_key} name={s.name} stroke={colors[i]} strokeWidth={2}
              dot={dataset.rows.length <= 24 ? { r: 4, strokeWidth: 2, fill: "#fff" } : false} activeDot={{ r: 5 }} />
          ))}
        </LineChart>
      );
      break;
    case "area":
      body = (
        <AreaChart data={dataset.rows} margin={margin}>
          {cartesianCommon}
          {spec.series.map((s, i) => (
            <Area key={s.data_key} type="monotone" dataKey={s.data_key} name={s.name} stroke={colors[i]} strokeWidth={2}
              fill={colors[i]} fillOpacity={0.15} stackId={spec.stacked ? "a" : undefined} />
          ))}
        </AreaChart>
      );
      break;
    case "scatter":
      body = (
        <ScatterChart margin={margin}>
          <CartesianGrid stroke={GRID} />
          <XAxis type="number" dataKey={spec.x_axis} name={label(spec.x_axis)} tick={AXIS} tickFormatter={tick} />
          <YAxis type="number" dataKey={spec.series[0]?.data_key} name={spec.series[0]?.name} tick={AXIS} tickFormatter={tick} width={64} />
          <Tooltip formatter={(v, n) => [fmt(v, String(n)), n]} cursor={{ strokeDasharray: "3 3" }} />
          {spec.series.slice(0, 3).map((s, i) => (
            <Scatter key={s.data_key} name={s.name} data={dataset.rows} fill={colors[i]} />
          ))}
        </ScatterChart>
      );
      break;
    default: // pie | donut
      body = (
        <PieChart>
          <Tooltip formatter={(v) => money(Number(v))} contentStyle={{ borderRadius: 8, fontSize: 12 }} />
          <Legend wrapperStyle={{ fontSize: 12 }} iconType="circle" formatter={legendText} layout="vertical" align="right" verticalAlign="middle" />
          <Pie data={pieRows} dataKey="value" nameKey="name" cx="40%" cy="50%" outerRadius="80%"
            innerRadius={spec.chart_type === "donut" ? "52%" : 0} paddingAngle={1} stroke="#fff" strokeWidth={2} isAnimationActive={false}>
            {pieRows.map((r, i) => <Cell key={r.name} fill={r.name === "Other" ? "#9aa3ae" : PALETTE[i % PALETTE.length]} />)}
          </Pie>
        </PieChart>
      );
  }

  return (
    <div className="card flex flex-col p-4">
      <div className="mb-2 flex items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{spec.title}</h3>
          <p className="text-xs text-slate-500">{spec.description}</p>
        </div>
        <button className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100" onClick={() => setShowTable((s) => !s)}
          title={showTable ? "Show chart" : "Show data table"} aria-label={showTable ? "Show chart" : "Show data table"}>
          {showTable ? <BarChart3 size={16} /> : <Table2 size={16} />}
        </button>
      </div>
      {showTable ? (
        <div className="overflow-auto" style={{ maxHeight: height }}>
          <table className="w-full text-xs">
            <thead className="sticky top-0 bg-white text-left text-slate-500">
              <tr>{[spec.x_axis, ...spec.series.map((s) => s.data_key)].map((c) => <th key={c} className="py-1 pr-3 font-medium">{dataset.column_labels?.[c] ?? label(c)}</th>)}</tr>
            </thead>
            <tbody>
              {dataset.rows.map((r, i) => (
                <tr key={i} className="border-t border-slate-100">
                  {[spec.x_axis, ...spec.series.map((s) => s.data_key)].map((c) => <td key={c} className="py-1 pr-3">{cell(r[c], c)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div style={{ height }}>
          <ResponsiveContainer width="100%" height="100%">{body}</ResponsiveContainer>
        </div>
      )}
      {!showTable && byDirection && <DirectionKey spec={spec} />}
      <p className="mt-1 text-[10px] text-slate-400">Source: {dataset.source_tool} · {dataset.dataset_id}</p>
    </div>
  );
}
