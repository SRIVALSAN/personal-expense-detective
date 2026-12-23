"""CSV parsing, column mapping, validation, duplicate detection and persistence."""
from __future__ import annotations

import hashlib
import io
import re
import threading
import time
import uuid
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import pandas as pd
from dateutil import parser as dateparser

from . import db
from .classification import classify_flow, derive_merchant, infer_category
from .schemas import (
    CommitResult,
    FilePreview,
    PreviewResponse,
    PreviewRow,
    RowIssue,
)

CANONICAL_COLUMNS = ["transaction_id", "date", "description", "amount", "type", "category", "account", "merchant", "balance"]
EXTRA_SOURCE_COLUMNS = ["debit_amount", "credit_amount"]

ALIASES: dict[str, list[str]] = {
    "transaction_id": ["transaction_id", "txn_id", "id", "transaction_no", "reference", "ref_no", "reference_number",
                       "reference_no", "chq_ref_no", "transaction_ref", "utr"],
    "date": ["date", "transaction_date", "txn_date", "value_date", "posting_date", "posted_date", "booking_date", "tran_date"],
    "description": ["description", "narration", "details", "particulars", "memo", "remarks", "transaction_details",
                    "transaction_description", "desc"],
    "amount": ["amount", "transaction_amount", "amt", "txn_amount", "amount_inr", "value"],
    "type": ["type", "transaction_type", "txn_type", "dr_cr", "cr_dr", "debit_credit", "drcr", "direction", "dr_cr_indicator"],
    "category": ["category", "expense_category", "txn_category", "spending_category"],
    "account": ["account", "account_name", "bank", "bank_name", "card", "source"],
    "merchant": ["merchant", "merchant_name", "payee", "vendor", "counterparty", "beneficiary"],
    "balance": ["balance", "closing_balance", "running_balance", "available_balance", "balance_amount"],
    "debit_amount": ["debit", "debit_amount", "withdrawal", "withdrawals", "withdrawal_amt", "withdrawal_amount",
                     "money_out", "paid_out", "dr_amount"],
    "credit_amount": ["credit", "credit_amount", "deposit", "deposits", "deposit_amt", "deposit_amount", "money_in",
                      "paid_in", "cr_amount"],
}

DATE_FORMATS = [
    "%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%m-%d-%Y", "%d.%m.%Y",
    "%d-%m-%y", "%d/%m/%y", "%m/%d/%y", "%d-%b-%Y", "%d %b %Y", "%d-%b-%y", "%d %b %y", "%d %B %Y",
    "%b %d, %Y", "%B %d, %Y", "%Y%m%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M", "%d-%m-%Y %H:%M:%S",
]

DEBIT_TOKENS = {"debit", "dr", "d", "withdrawal", "expense", "out", "debited", "payment", "purchase"}
CREDIT_TOKENS = {"credit", "cr", "c", "deposit", "income", "in", "credited", "refund"}

MAX_FILE_BYTES = 10 * 1024 * 1024
PREVIEW_TTL_SECONDS = 30 * 60
_previews: dict[str, tuple[float, list[dict[str, Any]], dict[str, Any]]] = {}
_preview_lock = threading.Lock()


class IngestionError(ValueError):
    pass


# ---------------------------------------------------------------- helpers

def _norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(h).strip().lower()).strip("_")


def to_money(value: float | Decimal | str) -> float:
    """Round half-up to 2 dp — the single precision rule for every stored amount."""
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def parse_amount(raw: Any) -> float | None:
    """Parse '₹1,234.50', '(450)', '450 Dr', '-450' etc. Returns signed float or None."""
    if raw is None:
        return None
    s = str(raw).strip()
    if s == "" or s.lower() in {"nan", "none", "null", "-"}:
        return None
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1]
    m = re.search(r"\b(dr|cr)\.?$", s, re.I)
    if m:
        negative = negative or m.group(1).lower() == "dr"
        s = s[: m.start()]
    s = re.sub(r"[^\d.\-]", "", s)
    if s.count("-") > 0:
        negative = negative or s.startswith("-")
        s = s.replace("-", "")
    if s in {"", "."}:
        return None
    try:
        val = Decimal(s)
    except InvalidOperation:
        return None
    return float(-val if negative else val)


def parse_type(raw: Any) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip().lower().rstrip(".")
    if s in DEBIT_TOKENS:
        return "DEBIT"
    if s in CREDIT_TOKENS:
        return "CREDIT"
    return None


def detect_date_format(values: list[str]) -> tuple[str | None, float, list[str]]:
    """Pick the strptime format that parses the most sample values. Returns (fmt, success_rate, notes)."""
    sample = [v.strip() for v in values if v and v.strip()][:500]
    if not sample:
        return None, 0.0, []
    scores: list[tuple[str, float]] = []
    for fmt in DATE_FORMATS:
        ok = 0
        for v in sample:
            try:
                datetime.strptime(v, fmt)
                ok += 1
            except ValueError:
                pass
        if ok:
            scores.append((fmt, ok / len(sample)))
    notes: list[str] = []
    if not scores:
        return None, 0.0, notes
    best_rate = max(r for _, r in scores)
    best = [f for f, r in scores if r == best_rate]
    fmt = best[0]
    if len(best) > 1 and {"%d/%m/%Y", "%m/%d/%Y"} <= set(best) | {fmt}:
        notes.append(
            "Dates are ambiguous between day-first and month-first; day-first (DD/MM/YYYY) was assumed."
        )
        fmt = next((f for f in best if f.startswith("%d")), fmt)
    return fmt, best_rate, notes


def parse_date(value: str, fmt: str | None) -> str | None:
    v = (value or "").strip()
    if not v:
        return None
    if fmt:
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            pass
    try:
        return dateparser.parse(v, dayfirst=True).date().isoformat()
    except (ValueError, OverflowError, TypeError):
        return None


def resolve_mapping(headers: list[str], override: dict[str, str] | None) -> tuple[dict[str, str], list[str]]:
    """Map canonical field -> source header. Returns (mapping, unmapped_headers)."""
    normalised = {_norm_header(h): h for h in headers}
    mapping: dict[str, str] = {}
    override = {k: v for k, v in (override or {}).items() if v}
    for canon, src in override.items():
        if canon not in CANONICAL_COLUMNS + EXTRA_SOURCE_COLUMNS:
            raise IngestionError(f"Unknown target field in column mapping: '{canon}'")
        if src not in headers:
            continue  # override targets another file in a multi-file upload
        mapping[canon] = src
    used = set(mapping.values())
    for canon in CANONICAL_COLUMNS + EXTRA_SOURCE_COLUMNS:
        if canon in mapping:
            continue
        for alias in ALIASES[canon]:
            src = normalised.get(alias)
            if src and src not in used:
                mapping[canon] = src
                used.add(src)
                break
    unmapped = [h for h in headers if h not in used]
    return mapping, unmapped


def _fingerprint(*parts: Any) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()


def _norm_text(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s.lower()).split())


def _clean(v: Any) -> str:
    if v is None:
        return ""
    s = str(v).strip()
    return "" if s.lower() in {"nan", "none", "null"} else s


# ---------------------------------------------------------------- parsing

def parse_file(filename: str, content: bytes, override: dict[str, str] | None) -> tuple[FilePreview, list[dict[str, Any]], list[RowIssue], list[str]]:
    if len(content) > MAX_FILE_BYTES:
        raise IngestionError(f"{filename}: file exceeds the 10 MB limit")
    if not filename.lower().endswith((".csv", ".txt")):
        raise IngestionError(f"{filename}: only .csv files are supported")
    text = None
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = content.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None or not text.strip():
        raise IngestionError(f"{filename}: file is empty or unreadable")
    try:
        frame = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, skipinitialspace=True, sep=None, engine="python")
    except Exception as exc:  # pandas raises many types
        raise IngestionError(f"{filename}: could not parse CSV ({exc})") from exc
    frame = frame.loc[:, [c for c in frame.columns if not str(c).startswith("Unnamed")]]
    headers = [str(c) for c in frame.columns]
    mapping, unmapped = resolve_mapping(headers, override)

    warnings: list[str] = []
    issues: list[RowIssue] = []
    missing_required = [f for f in ("date", "description") if f not in mapping]
    has_amount = "amount" in mapping or "debit_amount" in mapping or "credit_amount" in mapping
    if not has_amount:
        missing_required.append("amount")
    if missing_required:
        preview = FilePreview(filename=filename, total_rows=len(frame), detected_date_format=None,
                              column_mapping=mapping, unmapped_columns=unmapped, source_columns=headers,
                              missing_required_columns=missing_required)
        return preview, [], [], [f"{filename}: missing required column(s): {', '.join(missing_required)}"]

    type_mode = "column" if "type" in mapping else ("split" if ("debit_amount" in mapping or "credit_amount" in mapping) else "sign")
    if type_mode == "sign":
        warnings.append(f"{filename}: no 'type' column found — DEBIT/CREDIT inferred from the amount sign (negative = DEBIT).")
    elif type_mode == "split":
        warnings.append(f"{filename}: separate debit/credit amount columns detected and combined.")

    fmt, rate, notes = detect_date_format(frame[mapping["date"]].tolist())
    warnings.extend(f"{filename}: {n}" for n in notes)
    if fmt is None:
        warnings.append(f"{filename}: date format could not be detected; falling back to flexible parsing.")
    elif rate < 1.0:
        warnings.append(f"{filename}: detected date format {fmt} matched {rate:.0%} of rows; others parsed flexibly.")

    rows: list[dict[str, Any]] = []
    occurrence: dict[str, int] = {}
    seen_ids: set[str] = set()
    inferred_categories = 0
    for idx, rec in enumerate(frame.to_dict(orient="records")):
        row_no = idx + 2  # 1-based + header line
        get = lambda f: _clean(rec.get(mapping[f])) if f in mapping else ""  # noqa: E731
        problems: list[str] = []

        date_iso = parse_date(get("date"), fmt)
        if not date_iso:
            problems.append(f"invalid or missing date '{get('date')}'")
        description = get("description")
        if not description:
            problems.append("missing description")

        amount: float | None = None
        txn_type: str | None = None
        if type_mode == "split":
            d, c = parse_amount(get("debit_amount")), parse_amount(get("credit_amount"))
            if d and abs(d) > 0:
                amount, txn_type = abs(d), "DEBIT"
            elif c and abs(c) > 0:
                amount, txn_type = abs(c), "CREDIT"
            elif "amount" in mapping:
                a = parse_amount(get("amount"))
                if a is not None:
                    amount, txn_type = abs(a), ("DEBIT" if a < 0 else "CREDIT")
        else:
            a = parse_amount(get("amount"))
            if a is not None:
                amount = abs(a)
                if type_mode == "column":
                    txn_type = parse_type(get("type"))
                    if txn_type is None:
                        problems.append(f"invalid type '{get('type')}' (expected DEBIT or CREDIT)")
                    elif a < 0 and txn_type == "CREDIT":
                        warnings.append(f"{filename} row {row_no}: negative amount marked CREDIT — stored as CREDIT of {abs(a)}.")
                else:
                    txn_type = "DEBIT" if a < 0 else "CREDIT"
        if amount is None:
            problems.append(f"invalid or missing amount '{get('amount') or get('debit_amount') or get('credit_amount')}'")
        elif amount == 0:
            problems.append("amount is zero")

        if problems:
            issues.append(RowIssue(filename=filename, row_number=row_no, severity="error", message="; ".join(problems),
                                   raw={k: _clean(v) for k, v in rec.items()}))
            continue

        assert amount is not None and txn_type is not None and date_iso is not None
        amount = to_money(amount)
        merchant = get("merchant") or derive_merchant(description)
        category = get("category")
        category_inferred = False
        if not category:
            category = infer_category(description, merchant, txn_type) or "Uncategorised"
            category_inferred = True
            inferred_categories += 1
        account = get("account") or "Default"
        balance_raw = parse_amount(get("balance")) if "balance" in mapping else None
        txid = get("transaction_id")

        if txid:
            if txid in seen_ids:
                issues.append(RowIssue(filename=filename, row_number=row_no, severity="warning",
                                       message=f"duplicate transaction_id '{txid}' within file — row skipped",
                                       raw={k: _clean(v) for k, v in rec.items()}))
                continue
            seen_ids.add(txid)
            row_key = _fingerprint("id", account.lower(), txid)
        else:
            base = _fingerprint(date_iso, _norm_text(description), f"{amount:.2f}", txn_type, account.lower())
            n = occurrence.get(base, 0)
            occurrence[base] = n + 1
            if n > 0:
                issues.append(RowIssue(filename=filename, row_number=row_no, severity="warning",
                                       message="identical to an earlier row in this file (same date, description, amount) — kept as a separate transaction",
                                       raw={k: _clean(v) for k, v in rec.items()}))
            row_key = f"{base}#{n}"
            txid = f"AUTO-{base[:10].upper()}{'-' + str(n) if n else ''}"

        rows.append({
            "row_key": row_key, "transaction_id": txid, "date": date_iso, "description": description,
            "amount": amount, "type": txn_type, "category": category, "category_inferred": int(category_inferred),
            "account": account, "merchant": merchant,
            "balance": to_money(balance_raw) if balance_raw is not None else None,
            "flow_class": classify_flow(txn_type, category, description, merchant),
            "source_file": filename, "_row_number": row_no,
        })

    if inferred_categories:
        warnings.append(f"{filename}: {inferred_categories} row(s) had no category; categories were inferred from descriptions where possible.")
    missing_optional = [c for c in ("transaction_id", "category", "account", "merchant", "balance") if c not in mapping]
    preview = FilePreview(filename=filename, total_rows=len(frame), detected_date_format=fmt, column_mapping=mapping,
                          unmapped_columns=unmapped, source_columns=headers, missing_required_columns=[],
                          missing_optional_columns=missing_optional)
    return preview, rows, issues, warnings


def _existing_keys(keys: list[str]) -> set[str]:
    found: set[str] = set()
    with db.get_conn() as c:
        for i in range(0, len(keys), 500):
            chunk = keys[i:i + 500]
            q = f"SELECT row_key FROM transactions WHERE row_key IN ({','.join('?' * len(chunk))})"
            found.update(r["row_key"] for r in c.execute(q, chunk))
    return found


def build_preview(files: list[tuple[str, bytes]], override: dict[str, str] | None) -> PreviewResponse:
    if not files:
        raise IngestionError("No files uploaded")
    previews, all_rows, issues, warnings = [], [], [], []
    errors: list[str] = []
    for name, content in files:
        try:
            p, rows, iss, warn = parse_file(name, content, override)
        except IngestionError as exc:
            errors.append(str(exc))
            continue
        previews.append(p)
        if p.missing_required_columns:
            errors.extend(warn)
        else:
            warnings.extend(warn)
        all_rows.extend(rows)
        issues.extend(iss)

    # duplicates across files in the same batch, and against already-stored data
    batch_seen: set[str] = set()
    existing = _existing_keys([r["row_key"] for r in all_rows])
    for r in all_rows:
        if r["row_key"] in existing:
            r["_status"] = "duplicate_existing"
        elif r["row_key"] in batch_seen:
            r["_status"] = "duplicate_in_batch"
        else:
            r["_status"] = "new"
            batch_seen.add(r["row_key"])

    new_rows = [r for r in all_rows if r["_status"] == "new"]
    dup_existing = sum(r["_status"] == "duplicate_existing" for r in all_rows)
    dup_batch = sum(r["_status"] == "duplicate_in_batch" for r in all_rows)
    if dup_existing:
        warnings.append(f"{dup_existing} transaction(s) already exist in your data and will be skipped.")
    if dup_batch:
        warnings.append(f"{dup_batch} transaction(s) appear in more than one uploaded file and will be imported once.")
    refunds = sum(r["flow_class"] == "refund" for r in new_rows)
    other_credits = sum(r["flow_class"] == "other_credit" for r in new_rows)
    if refunds:
        warnings.append(f"{refunds} credit(s) classified as refunds — they reduce net spend but are not counted as income.")
    if other_credits:
        warnings.append(f"{other_credits} credit(s) could not be classified as income/refund/transfer and are reported as 'other credits', not income.")

    token = uuid.uuid4().hex
    with _preview_lock:
        now = time.time()
        for k in [k for k, (t, _, _) in _previews.items() if now - t > PREVIEW_TTL_SECONDS]:
            _previews.pop(k, None)
        _previews[token] = (now, new_rows, {"filenames": [p.filename for p in previews], "received": len(all_rows) + sum(i.severity == "error" for i in issues),
                                            "invalid": sum(i.severity == "error" for i in issues), "duplicates": dup_existing + dup_batch})

    preview_rows = [
        PreviewRow(row_number=r["_row_number"], filename=r["source_file"], status=r["_status"],
                   transaction_id=r["transaction_id"], date=r["date"], description=r["description"], amount=r["amount"],
                   type=r["type"], category=r["category"], category_inferred=bool(r["category_inferred"]),
                   account=r["account"], merchant=r["merchant"], balance=r["balance"], flow_class=r["flow_class"])
        for r in all_rows[:100]
    ]
    return PreviewResponse(
        preview_token=token, files=previews, total_rows=sum(p.total_rows for p in previews), valid_rows=len(all_rows),
        new_rows=len(new_rows), duplicate_rows=dup_existing + dup_batch,
        invalid_rows=sum(i.severity == "error" for i in issues), errors=errors,
        warnings=warnings, row_issues=issues[:300], preview_rows=preview_rows,
        can_commit=len(new_rows) > 0,
    )


def commit_preview(token: str) -> CommitResult:
    with _preview_lock:
        entry = _previews.pop(token, None)
    if entry is None:
        raise IngestionError("Preview expired or not found — please upload the file(s) again")
    _, rows, meta = entry
    upload_id = f"UPL-{uuid.uuid4().hex[:8].upper()}"
    now = db.utcnow()
    inserted = 0
    with db.get_conn() as c:
        for r in rows:
            cur = c.execute(
                "INSERT OR IGNORE INTO transactions(row_key, transaction_id, date, description, amount, type, category,"
                " category_inferred, account, merchant, balance, flow_class, source_file, upload_id, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (r["row_key"], r["transaction_id"], r["date"], r["description"], r["amount"], r["type"], r["category"],
                 r["category_inferred"], r["account"], r["merchant"], r["balance"], r["flow_class"], r["source_file"],
                 upload_id, now),
            )
            inserted += cur.rowcount
        skipped = len(rows) - inserted + meta["duplicates"]
        c.execute(
            "INSERT INTO uploads(upload_id, filenames, rows_received, rows_inserted, duplicates_skipped, invalid_rows, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (upload_id, ", ".join(meta["filenames"]), meta["received"], inserted, skipped, meta["invalid"], now),
        )
        total = c.execute("SELECT COUNT(*) AS n FROM transactions").fetchone()["n"]
    from .data_store import invalidate_cache
    invalidate_cache()
    return CommitResult(upload_id=upload_id, rows_inserted=inserted, duplicates_skipped=skipped,
                        invalid_rows=meta["invalid"], total_transactions=total)


SAMPLE_TEMPLATE = Path(__file__).resolve().parent.parent.parent / "sample_data" / "sample_template.csv"
