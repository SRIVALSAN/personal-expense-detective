"""Generate deterministic demo data: 1 Sep - 25 Dec 2026 transactions with salary, bills, subscriptions,
refunds, transfers and a few outliers. Also writes an 'alternative format' bank export to demo column mapping.

    python sample_data/generate_sample.py
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)
OUT = Path(__file__).resolve().parent
START, END = date(2026, 9, 1), date(2026, 12, 25)

rows: list[dict] = []


def add(d: date, desc: str, amount: float, typ: str, cat: str, merchant: str, account: str = "HDFC") -> None:
    rows.append({"date": d, "description": desc, "amount": round(amount, 2), "type": typ, "category": cat,
                 "account": account, "merchant": merchant})


d = START
while d <= END:
    dow = d.weekday()
    weekend = dow >= 5
    dec_boost = 1.35 if d.month == 12 else 1.0
    if d.day == 1:
        add(d, "Salary Credit - ACME Corp", 85000, "CREDIT", "Salary", "ACME Corp")
        add(d, "House Rent - Landlord", 22000, "DEBIT", "Rent", "Landlord")
    if d.day == 3:
        add(d, "Electricity Bill KSEB", random.uniform(1800, 2600), "DEBIT", "Utilities", "KSEB")
    if d.day == 5:
        add(d, "Netflix Subscription", 649, "DEBIT", "Subscriptions", "Netflix")
        add(d, "Car Loan EMI", 12500, "DEBIT", "EMI & Loans", "HDFC Auto Loan")
    if d.day == 8:
        add(d, "Spotify Premium", 119, "DEBIT", "Subscriptions", "Spotify")
        add(d, "Airtel Broadband", 999, "DEBIT", "Utilities", "Airtel")
    if d.day == 12:
        add(d, "Gym Membership - FitZone", 1500, "DEBIT", "Health", "FitZone")
    if d.day == 15:
        add(d, "Transfer to savings - self transfer", 10000, "DEBIT", "Transfer", "Self")
        add(d, "SIP Mutual Fund", 5000, "DEBIT", "Investments", "Groww")
    if d.day == 20:
        add(d, "Google One storage", 130, "DEBIT", "Subscriptions", "Google One")
    if d.day == 28 and d.month in (10, 12):
        add(d, "Interest credit savings", round(random.uniform(300, 600), 2), "CREDIT", "Interest", "HDFC Bank")
    # daily discretionary spend
    if random.random() < (0.75 if weekend else 0.5):
        m = random.choice(["Swiggy", "Zomato", "Swiggy", "Starbucks"])
        add(d, f"{m} Order", random.uniform(250, 900) * (1.4 if weekend else 1) * dec_boost, "DEBIT", "Food", m, "ICICI Card")
    if random.random() < 0.25:
        add(d, "BigBasket groceries", random.uniform(800, 2500), "DEBIT", "Groceries", "BigBasket")
    if random.random() < 0.3:
        add(d, "Uber Trip", random.uniform(150, 550), "DEBIT", "Transport", "Uber", "ICICI Card")
    if weekend and random.random() < 0.35:
        add(d, "Amazon Purchase", random.uniform(500, 4000) * dec_boost, "DEBIT", "Shopping", "Amazon", "ICICI Card")
    if weekend and random.random() < 0.2:
        add(d, "Movie tickets BookMyShow", random.uniform(400, 1200), "DEBIT", "Entertainment", "BookMyShow", "ICICI Card")
    d += timedelta(days=1)

# irregular events and outliers
add(date(2026, 10, 18), "Flight tickets IndiGo", 14800, "DEBIT", "Travel", "IndiGo", "ICICI Card")
add(date(2026, 10, 24), "Refund - Amazon return", 2100, "CREDIT", "Refund", "Amazon", "ICICI Card")
add(date(2026, 11, 9), "Diwali shopping - Myntra", 9800, "DEBIT", "Shopping", "Myntra", "ICICI Card")
add(date(2026, 12, 13), "iPhone purchase - Apple Store", 79900, "DEBIT", "Shopping", "Apple Store", "ICICI Card")
add(date(2026, 12, 16), "Credit card payment", 45000, "DEBIT", "Transfer", "ICICI Card Payment")
add(date(2026, 12, 19), "Swiggy Order - party", 6200, "DEBIT", "Food", "Swiggy", "ICICI Card")
add(date(2026, 12, 20), "Freelance payment received", 15000, "CREDIT", "Income", "Client XYZ")
add(date(2026, 12, 21), "Refund - Swiggy cancelled order", 450, "CREDIT", "Refund", "Swiggy", "ICICI Card")
add(date(2026, 12, 24), "Christmas gifts - Amazon", 4850, "DEBIT", "Shopping", "Amazon", "ICICI Card")
add(date(2026, 12, 24), "Christmas cake - bakery", 1250, "DEBIT", "Food", "Bakery", "ICICI Card")
add(date(2026, 12, 25), "Christmas dinner - restaurant", 3400, "DEBIT", "Food", "Restaurant", "ICICI Card")

rows.sort(key=lambda r: (r["date"], r["description"]))
# Same simple format as the template: one debit (money out) or credit (money in) amount per row, no balance.
with (OUT / "sample_transactions.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["date", "description", "debit", "credit", "category", "merchant", "account"])
    w.writeheader()
    for r in rows:
        w.writerow({"date": r["date"].isoformat(), "description": r["description"],
                    "debit": r["amount"] if r["type"] == "DEBIT" else "", "credit": r["amount"] if r["type"] == "CREDIT" else "",
                    "category": r["category"], "merchant": r["merchant"], "account": r["account"]})

# Alternative bank export: different headers, DD/MM/YYYY dates, withdrawal/deposit columns, no category.
with (OUT / "alt_format_bank_export.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Txn Date", "Narration", "Withdrawal Amt", "Deposit Amt"])
    for r in [(date(2026, 12, 22), "UPI/ZOMATO/order 88123", 540, ""), (date(2026, 12, 22), "NEFT SALARY BONUS ACME", "", 20000),
              (date(2026, 12, 22), "POS STARBUCKS MG ROAD", 380, ""), (date(2026, 12, 22), "UPI/REFUND/MYNTRA RETURN", "", 1299),
              (date(2026, 12, 22), "ATM CASH WDL", 3000, "")]:
        w.writerow([r[0].strftime("%d/%m/%Y"), r[1], r[2], r[3]])

print(f"Wrote {len(rows)} transactions to sample_transactions.csv and alt_format_bank_export.csv")
