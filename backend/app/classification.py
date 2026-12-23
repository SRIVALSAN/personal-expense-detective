"""Deterministic transaction classification.

Sign convention (see README):
  * ``amount`` is ALWAYS stored as a positive number rounded to 2 decimal places.
  * Direction is carried by ``type``: DEBIT = money out, CREDIT = money in.
  * ``signed_amount`` (derived, never stored) = +amount for CREDIT, -amount for DEBIT.

Flow classes decide what counts as income / expenditure:
  CREDIT -> income | refund | transfer_in | other_credit
  DEBIT  -> expense | transfer_out

Only ``income`` counts as income. Refunds and incoming transfers are never treated as income.
Credits that cannot be classified confidently become ``other_credit`` (reported separately).
Internal transfers (both directions) are excluded from income and expenditure.
"""
from __future__ import annotations

import re

INCOME_CATEGORIES = {"salary", "income", "interest", "dividend", "bonus", "wages", "payroll", "freelance", "rental income", "pension"}
REFUND_CATEGORIES = {"refund", "refunds", "reversal", "cashback", "chargeback"}
TRANSFER_CATEGORIES = {"transfer", "transfers", "self transfer", "internal transfer", "credit card payment", "card payment"}

REFUND_RE = re.compile(r"\b(refund|refunded|reversal|reversed|cashback|cash back|chargeback|return credit)\b", re.I)
TRANSFER_RE = re.compile(
    r"\b(self[\s-]?transfer|own account|to self|from self|internal transfer|sweep|credit card payment|cc payment|"
    r"card bill payment|cc bill|transfer to savings|transfer from savings|fd (closure|premature)|account transfer)\b",
    re.I,
)
INCOME_RE = re.compile(r"\b(salary|payroll|wages|interest (credit|paid|earned)|int\.? ?cr|dividend|bonus|pension|stipend)\b", re.I)

# Lightweight keyword -> category inference, used ONLY when the CSV has no category for a row.
CATEGORY_KEYWORDS: list[tuple[str, re.Pattern[str]]] = [
    ("Food", re.compile(r"swiggy|zomato|restaurant|cafe|coffee|starbucks|pizza|domino|mcdonald|kfc|burger|bakery|food|dining|eatery", re.I)),
    ("Groceries", re.compile(r"bigbasket|blinkit|zepto|grofers|dmart|grocery|supermarket|reliance fresh|more retail|instamart", re.I)),
    ("Shopping", re.compile(r"amazon|flipkart|myntra|ajio|nykaa|meesho|mall|store|shopping|decathlon|ikea", re.I)),
    ("Subscriptions", re.compile(r"netflix|spotify|prime video|hotstar|disney|youtube premium|apple\.com|icloud|google one|subscription|chatgpt|openai", re.I)),
    ("Utilities", re.compile(r"electricity|kseb|bescom|tneb|water bill|gas bill|broadband|internet|wifi|airtel|jio|vodafone|vi postpaid|bsnl|recharge|utility", re.I)),
    ("Transport", re.compile(r"uber|ola|rapido|metro|fuel|petrol|diesel|irctc|railway|bus|parking|fastag|toll|indian oil|hpcl|bpcl", re.I)),
    ("Travel", re.compile(r"makemytrip|goibibo|airline|indigo|vistara|air india|hotel|airbnb|oyo|booking\.com|cleartrip", re.I)),
    ("Health", re.compile(r"pharmacy|apollo|medplus|hospital|clinic|doctor|1mg|pharmeasy|netmeds|diagnostic|lab test", re.I)),
    ("Entertainment", re.compile(r"bookmyshow|pvr|inox|cinema|movie|concert|gaming|steam", re.I)),
    ("Rent", re.compile(r"\brent\b|landlord|lease", re.I)),
    ("Insurance", re.compile(r"insurance|lic |policy premium|premium", re.I)),
    ("Education", re.compile(r"school|college|tuition|course|udemy|coursera|fees", re.I)),
    ("EMI & Loans", re.compile(r"\bemi\b|loan|mortgage", re.I)),
    ("Investments", re.compile(r"mutual fund|\bsip\b|zerodha|groww|upstox|stocks|nps|ppf", re.I)),
    ("Cash Withdrawal", re.compile(r"\batm\b|cash withdrawal|cash wdl", re.I)),
]

MERCHANT_NOISE_RE = re.compile(
    r"\b(upi|pos|neft|imps|rtgs|ach|nach|ecom|purchase|payment|txn|transaction|debit|credit|card|order|ref|no|online|bill)\b",
    re.I,
)


def infer_category(description: str, merchant: str, txn_type: str) -> str | None:
    text = f"{merchant} {description}"
    if txn_type == "CREDIT":
        if REFUND_RE.search(text):
            return "Refund"
        if INCOME_RE.search(text):
            return "Salary" if re.search(r"salary|payroll|wages", text, re.I) else "Income"
        if TRANSFER_RE.search(text):
            return "Transfer"
        return None
    if TRANSFER_RE.search(text):
        return "Transfer"
    for category, pattern in CATEGORY_KEYWORDS:
        if pattern.search(text):
            return category
    return None


def derive_merchant(description: str) -> str:
    """Best-effort merchant name from a free-text description."""
    text = re.sub(r"[/|*@#:_\-]+", " ", description)
    text = re.sub(r"\d{4,}", " ", text)
    text = MERCHANT_NOISE_RE.sub(" ", text)
    words = [w for w in text.split() if len(w) > 1]
    if not words:
        return description.strip()[:40] or "Unknown"
    return " ".join(words[:3]).title()


def classify_flow(txn_type: str, category: str, description: str, merchant: str) -> str:
    cat = (category or "").strip().lower()
    text = f"{merchant} {description}"
    if txn_type == "CREDIT":
        if cat in REFUND_CATEGORIES or REFUND_RE.search(text):
            return "refund"
        if cat in TRANSFER_CATEGORIES or TRANSFER_RE.search(text):
            return "transfer_in"
        if cat in INCOME_CATEGORIES or INCOME_RE.search(text):
            return "income"
        return "other_credit"
    if cat in TRANSFER_CATEGORIES or TRANSFER_RE.search(text):
        return "transfer_out"
    return "expense"


def normalise_merchant_key(merchant: str) -> str:
    """Key used to group merchant variants (e.g. 'NETFLIX.COM' and 'Netflix')."""
    key = re.sub(r"[^a-z0-9 ]", " ", merchant.lower())
    key = re.sub(r"\b(com|in|india|pvt|ltd|private|limited|inc|llp|www)\b", " ", key)
    return " ".join(key.split()) or merchant.lower()
