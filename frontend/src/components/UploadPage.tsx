import { useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, Loader2, Trash2, UploadCloud, X, XCircle } from "lucide-react";
import { api } from "../api";
import type { CommitResult, PreviewResponse } from "../types";
import { money } from "../format";

const TARGET_FIELDS = ["date", "description", "debit_amount", "credit_amount", "category", "merchant", "account", "transaction_id", "amount", "type"];
const REQUIRED = new Set(["date", "description"]);

const STATUS_STYLE: Record<string, string> = {
  new: "bg-emerald-50 text-emerald-700",
  duplicate_existing: "bg-amber-50 text-amber-700",
  duplicate_in_batch: "bg-amber-50 text-amber-700",
};

export default function UploadPage({ onImported, transactionCount }: { onImported: () => void; transactionCount: number }) {
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CommitResult | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const addFiles = (list: FileList | null) => {
    if (!list) return;
    const csvs = Array.from(list).filter((f) => /\.(csv|txt)$/i.test(f.name));
    if (csvs.length < list.length) setError("Only .csv files are accepted; other files were ignored.");
    setFiles((prev) => [...prev, ...csvs.filter((f) => !prev.some((p) => p.name === f.name && p.size === f.size))]);
    setPreview(null);
    setResult(null);
  };

  const runPreview = async (map = mapping) => {
    setBusy(true);
    setError(null);
    try {
      setPreview(await api.preview(files, map));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const commit = async () => {
    if (!preview) return;
    setBusy(true);
    setError(null);
    try {
      setResult(await api.commit(preview.preview_token));
      setPreview(null);
      setFiles([]);
      setMapping({});
      onImported();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const clearAll = async () => {
    if (!confirm("Delete ALL stored transactions? This cannot be undone.")) return;
    await api.clear();
    setResult(null);
    onImported();
  };

  const sourceColumns = Array.from(new Set(preview?.files.flatMap((f) => f.source_columns) ?? []));
  const effectiveMapping = preview?.files[0]?.column_mapping ?? {};

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Upload transactions</h1>
          <p className="text-sm text-slate-500">
            Bank or card CSV exports. Multiple files are merged; duplicates are detected automatically.
            {transactionCount > 0 && <> You currently have <b>{transactionCount}</b> transactions stored.</>}
          </p>
        </div>
        <div className="flex gap-2">
          <a className="btn-ghost" href="/api/upload/template" download>
            <Download size={16} /> Sample template
          </a>
          {transactionCount > 0 && (
            <button className="btn-ghost text-red-600" onClick={clearAll}>
              <Trash2 size={16} /> Clear data
            </button>
          )}
        </div>
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); addFiles(e.dataTransfer.files); }}
        onClick={() => inputRef.current?.click()}
        className={`card flex cursor-pointer flex-col items-center justify-center gap-2 border-2 border-dashed p-10 text-center transition ${dragging ? "border-blue-400 bg-blue-50" : "border-slate-300"}`}
      >
        <UploadCloud className="text-slate-400" size={36} />
        <p className="font-medium">Drag & drop CSV files here, or click to browse</p>
        <p className="text-xs text-slate-500">Required: date, description, and a debit (money out) or credit (money in) amount on each row · Optional: category, merchant, account</p>
        <input ref={inputRef} type="file" accept=".csv,text/csv" multiple hidden onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
      </div>

      {files.length > 0 && (
        <div className="card p-4">
          <div className="flex flex-wrap items-center gap-2">
            {files.map((f) => (
              <span key={f.name} className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-sm">
                <FileSpreadsheet size={14} /> {f.name} <span className="text-slate-400">({(f.size / 1024).toFixed(1)} KB)</span>
                <button aria-label={`Remove ${f.name}`} onClick={() => { setFiles(files.filter((x) => x !== f)); setPreview(null); }}><X size={14} /></button>
              </span>
            ))}
            <button className="btn-primary ml-auto" disabled={busy} onClick={() => runPreview()}>
              {busy ? <Loader2 className="animate-spin" size={16} /> : <CheckCircle2 size={16} />} Validate & preview
            </button>
          </div>
        </div>
      )}

      {error && <div className="card flex items-start gap-2 border-red-200 bg-red-50 p-3 text-sm text-red-700"><XCircle size={16} className="mt-0.5" />{error}</div>}

      {result && (
        <div className="card flex items-start gap-3 border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
          <CheckCircle2 className="mt-0.5" size={18} />
          <div>
            <p className="font-semibold">Import complete ({result.upload_id})</p>
            <p>{result.rows_inserted} transactions added · {result.duplicates_skipped} duplicates skipped · {result.invalid_rows} invalid rows rejected · {result.total_transactions} total stored.</p>
          </div>
        </div>
      )}

      {preview && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {[["Rows read", preview.total_rows], ["Valid", preview.valid_rows], ["New", preview.new_rows], ["Duplicates", preview.duplicate_rows], ["Invalid", preview.invalid_rows]].map(([k, v]) => (
              <div key={k} className="card p-3"><p className="text-xs text-slate-500">{k}</p><p className="text-xl font-semibold">{v}</p></div>
            ))}
          </div>

          {preview.errors.length > 0 && (
            <div className="card border-red-200 bg-red-50 p-3 text-sm text-red-700">
              <p className="mb-1 flex items-center gap-1.5 font-semibold"><XCircle size={16} /> Errors</p>
              <ul className="list-disc pl-5">{preview.errors.map((e) => <li key={e}>{e}</li>)}</ul>
            </div>
          )}
          {preview.warnings.length > 0 && (
            <div className="card border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
              <p className="mb-1 flex items-center gap-1.5 font-semibold"><AlertTriangle size={16} /> Warnings</p>
              <ul className="list-disc pl-5">{preview.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
            </div>
          )}

          <div className="card p-4">
            <h2 className="mb-1 text-sm font-semibold">Column mapping</h2>
            <p className="mb-3 text-xs text-slate-500">
              Detected automatically from header names{preview.files.map((f) => f.detected_date_format ? ` · ${f.filename}: dates as ${f.detected_date_format}` : "").join("")}. Adjust and re-validate if something is wrong (overrides apply to every file that contains the chosen column).
            </p>
            <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
              {TARGET_FIELDS.map((field) => (
                <label key={field} className="text-xs">
                  <span className="mb-0.5 block text-slate-600">{field}{REQUIRED.has(field) && <span className="text-red-500"> *</span>}</span>
                  <select className="input w-full" value={mapping[field] ?? effectiveMapping[field] ?? ""}
                    onChange={(e) => setMapping({ ...mapping, [field]: e.target.value })}>
                    <option value="">— not mapped —</option>
                    {sourceColumns.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </label>
              ))}
            </div>
            <button className="btn-ghost mt-3" disabled={busy} onClick={() => runPreview(mapping)}>Re-validate with this mapping</button>
          </div>

          {preview.row_issues.length > 0 && (
            <div className="card max-h-56 overflow-auto p-4">
              <h2 className="mb-2 text-sm font-semibold">Row issues ({preview.row_issues.length})</h2>
              <ul className="space-y-1 text-xs">
                {preview.row_issues.map((r, i) => (
                  <li key={i} className={r.severity === "error" ? "text-red-700" : "text-amber-700"}>
                    <b>{r.severity.toUpperCase()}</b> {r.filename} row {r.row_number}: {r.message}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="card overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-100 p-4">
              <h2 className="text-sm font-semibold">Preview (first {preview.preview_rows.length} valid rows)</h2>
              <button className="btn-primary" disabled={!preview.can_commit || busy} onClick={commit}>
                {busy ? <Loader2 className="animate-spin" size={16} /> : <CheckCircle2 size={16} />} Import {preview.new_rows} new transactions
              </button>
            </div>
            <div className="max-h-[420px] overflow-auto">
              <table className="w-full text-xs">
                <thead className="sticky top-0 bg-slate-50 text-left text-slate-500">
                  <tr>{["Status", "Date", "Description", "Merchant", "Category", "Account", "Type", "Class", "Amount"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
                </thead>
                <tbody>
                  {preview.preview_rows.map((r, i) => (
                    <tr key={i} className="border-t border-slate-100">
                      <td className="px-3 py-1.5"><span className={`rounded px-1.5 py-0.5 ${STATUS_STYLE[r.status]}`}>{r.status.replace(/_/g, " ")}</span></td>
                      <td className="px-3 py-1.5 whitespace-nowrap">{r.date}</td>
                      <td className="px-3 py-1.5">{r.description}</td>
                      <td className="px-3 py-1.5">{r.merchant}</td>
                      <td className="px-3 py-1.5">{r.category}{r.category_inferred && <span className="ml-1 text-slate-400" title="Inferred from description">*</span>}</td>
                      <td className="px-3 py-1.5">{r.account}</td>
                      <td className="px-3 py-1.5">{r.type}</td>
                      <td className="px-3 py-1.5 text-slate-500">{r.flow_class.replace("_", " ")}</td>
                      <td className={`px-3 py-1.5 text-right tabular-nums ${r.type === "CREDIT" ? "text-emerald-700" : ""}`}>{r.type === "CREDIT" ? "+" : "−"}{money(r.amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
