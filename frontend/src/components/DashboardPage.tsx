import { useEffect, useState } from "react";
import { ArrowDownCircle, ArrowUpCircle, CalendarDays, Hash, Loader2, Scale, TrendingUp, Upload } from "lucide-react";
import { api, type DashboardFilters } from "../api";
import type { DashboardResponse } from "../types";
import { money, setCurrency } from "../format";
import ChartRenderer from "./ChartRenderer";

export default function DashboardPage({ refreshKey, goUpload }: { refreshKey: number; goUpload: () => void }) {
  const [filters, setFilters] = useState<DashboardFilters>({});
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    setLoading(true);
    api.dashboard(filters)
      .then((d) => { if (live) { setCurrency(d.currency); setData(d); setError(null); } })
      .catch((e) => live && setError((e as Error).message))
      .finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [filters, refreshKey]);

  const set = (k: keyof DashboardFilters, v: string) => setFilters((f) => ({ ...f, [k]: v || undefined }));

  if (!loading && data && !data.has_data) {
    return (
      <div className="card mx-auto mt-10 max-w-lg p-10 text-center">
        <Upload className="mx-auto mb-3 text-slate-400" size={36} />
        <h2 className="text-lg font-semibold">No transactions yet</h2>
        <p className="mb-4 text-sm text-slate-500">Upload a bank or credit-card CSV to see your financial overview.</p>
        <button className="btn-primary mx-auto" onClick={goUpload}>Upload CSV</button>
      </div>
    );
  }

  const c = data?.cards;
  const o = data?.options;
  const cards = c ? [
    { label: "Total income", value: money(c.total_income), icon: ArrowUpCircle, hint: c.total_refunds ? `+ ${money(c.total_refunds)} refunds (not income)` : "Classified income only" },
    { label: "Total expenditure", value: money(c.total_expenditure), icon: ArrowDownCircle, hint: "Excludes internal transfers" },
    { label: "Net cash flow", value: money(c.net_cash_flow), icon: Scale, hint: "Income + refunds + other credits − expenses", tone: c.net_cash_flow < 0 ? "text-red-600" : "text-emerald-700" },
    { label: "Avg daily expenditure", value: money(c.average_daily_expenditure), icon: CalendarDays, hint: `${c.date_start} → ${c.date_end}` },
    { label: "Largest transaction", value: money(c.largest_transaction_amount), icon: TrendingUp, hint: c.largest_transaction_label ?? "" },
    { label: "Total transactions", value: c.total_transactions.toLocaleString("en-IN"), icon: Hash, hint: "In the current filter" },
  ] : [];

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Financial overview</h1>
          <p className="text-sm text-slate-500">All figures are computed from your uploaded transactions.</p>
        </div>
        {loading && <Loader2 className="animate-spin text-slate-400" />}
      </div>

      {/* Filters: one row above the charts */}
      <div className="card flex flex-wrap items-end gap-3 p-3">
        <label className="text-xs text-slate-600">From
          <input type="date" className="input mt-0.5 block" min={o?.min_date ?? undefined} max={o?.max_date ?? undefined}
            value={filters.start_date ?? ""} onChange={(e) => set("start_date", e.target.value)} />
        </label>
        <label className="text-xs text-slate-600">To
          <input type="date" className="input mt-0.5 block" min={o?.min_date ?? undefined} max={o?.max_date ?? undefined}
            value={filters.end_date ?? ""} onChange={(e) => set("end_date", e.target.value)} />
        </label>
        {([["category", "Category", o?.categories], ["account", "Account", o?.accounts], ["merchant", "Merchant", o?.merchants]] as const).map(([k, l, opts]) => (
          <label key={k} className="text-xs text-slate-600">{l}
            <select className="input mt-0.5 block max-w-[180px]" value={filters[k] ?? ""} onChange={(e) => set(k, e.target.value)}>
              <option value="">All</option>
              {(opts ?? []).map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
          </label>
        ))}
        <label className="text-xs text-slate-600">Type
          <select className="input mt-0.5 block" value={filters.type ?? ""} onChange={(e) => set("type", e.target.value)}>
            <option value="">All</option><option value="DEBIT">Debit</option><option value="CREDIT">Credit</option>
          </select>
        </label>
        {Object.values(filters).some(Boolean) && <button className="btn-ghost" onClick={() => setFilters({})}>Reset</button>}
        <span className="ml-auto text-xs text-slate-500">{data?.filtered_count ?? 0} transactions</span>
      </div>

      {error && <div className="card border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}

      {data && !c && <div className="card p-6 text-center text-sm text-slate-500">No transactions match these filters.</div>}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
        {cards.map(({ label, value, icon: Icon, hint, tone }) => (
          <div key={label} className="card p-4">
            <div className="flex items-center gap-1.5 text-xs text-slate-500"><Icon size={14} />{label}</div>
            <p className={`mt-1 text-lg font-semibold tabular-nums ${tone ?? ""}`}>{value}</p>
            <p className="truncate text-[11px] text-slate-400" title={hint}>{hint}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {data?.charts.map((ch) => <ChartRenderer key={ch.spec.chart_id} chart={ch} />)}
      </div>
    </div>
  );
}
