"""Loads the persisted transactions into a cached, typed pandas DataFrame."""
from __future__ import annotations

import threading

import numpy as np
import pandas as pd

from . import db
from .classification import normalise_merchant_key

_cache: pd.DataFrame | None = None
_cache_lock = threading.Lock()

COLUMNS = ["transaction_id", "date", "description", "amount", "type", "category", "category_inferred", "account",
           "merchant", "balance", "flow_class", "source_file"]


def invalidate_cache() -> None:
    global _cache
    with _cache_lock:
        _cache = None


def load_transactions() -> pd.DataFrame:
    """Return a copy of all transactions with derived columns.

    Derived columns: signed_amount (+credit / -debit), merchant_key, weekday, is_weekend, month.
    """
    global _cache
    with _cache_lock:
        if _cache is None:
            with db.get_conn() as c:
                rows = [dict(r) for r in c.execute(f"SELECT {', '.join(COLUMNS)} FROM transactions ORDER BY date, transaction_id")]
            df = pd.DataFrame(rows, columns=COLUMNS)
            df["date"] = pd.to_datetime(df["date"])
            df["amount"] = df["amount"].astype(float).round(2)
            df["balance"] = pd.to_numeric(df["balance"], errors="coerce")
            df["signed_amount"] = np.where(df["type"] == "CREDIT", df["amount"], -df["amount"]).round(2)
            df["merchant_key"] = df["merchant"].astype(str).map(normalise_merchant_key)
            df["weekday"] = df["date"].dt.day_name()
            df["is_weekend"] = df["date"].dt.day_of_week >= 5
            df["month"] = df["date"].dt.strftime("%Y-%m")
            _cache = df
        return _cache.copy()


def clear_all_transactions() -> int:
    with db.get_conn() as c:
        n = c.execute("SELECT COUNT(*) AS n FROM transactions").fetchone()["n"]
        c.execute("DELETE FROM transactions")
    invalidate_cache()
    return n


def apply_filters(df: pd.DataFrame, start_date: str | None = None, end_date: str | None = None,
                  categories: list[str] | None = None, accounts: list[str] | None = None,
                  merchants: list[str] | None = None, txn_type: str | None = None) -> pd.DataFrame:
    if start_date:
        df = df[df["date"] >= pd.Timestamp(start_date)]
    if end_date:
        df = df[df["date"] <= pd.Timestamp(end_date)]
    if categories:
        df = df[df["category"].isin(categories)]
    if accounts:
        df = df[df["account"].isin(accounts)]
    if merchants:
        df = df[df["merchant"].isin(merchants)]
    if txn_type in ("DEBIT", "CREDIT"):
        df = df[df["type"] == txn_type]
    return df


def expenses(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["flow_class"] == "expense"]


def income(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["flow_class"] == "income"]
