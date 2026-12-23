let currency = "INR";
export const setCurrency = (c: string) => (currency = c);

export function money(v: number | null | undefined, compact = false): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    maximumFractionDigits: compact ? 1 : 2,
    notation: compact ? "compact" : "standard",
  }).format(v);
}

export function num(v: number): string {
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(v);
}

export function evidenceValue(value: number, unit: string | null): string {
  if (!unit) return num(value);
  if (unit === currency || unit.toUpperCase() === "INR" || unit === "₹") return money(value);
  if (unit === "%") return `${num(value)}%`;
  return `${num(value)} ${unit}`;
}

export function cell(v: unknown, column: string): string {
  if (typeof v === "number") {
    return /amount|total|average|cost|expenditure|income|net|period_\d|difference/i.test(column) ? money(v) : num(v);
  }
  if (typeof v === "boolean") return v ? "Yes" : "No";
  return v === null || v === undefined ? "—" : String(v);
}

export const label = (k: string) => k.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
