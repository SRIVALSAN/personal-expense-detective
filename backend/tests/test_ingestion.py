from app.data_store import load_transactions
from app.ingestion import build_preview, commit_preview, detect_date_format, parse_amount, parse_type

from .conftest import SAMPLE


def test_parse_helpers():
    assert parse_amount("₹1,234.50") == 1234.5
    assert parse_amount("(450)") == -450
    assert parse_amount("450 Dr") == -450
    assert parse_amount("") is None
    assert parse_type("dr") == "DEBIT" and parse_type("Credit") == "CREDIT" and parse_type("x") is None
    fmt, rate, notes = detect_date_format(["13/12/2026", "01/12/2026"])
    assert fmt == "%d/%m/%Y" and rate == 1.0


def test_preview_commit_and_dedupe(loaded):
    assert loaded.rows_inserted > 150
    df = load_transactions()
    assert set(df["type"]) == {"DEBIT", "CREDIT"}
    assert (df["amount"] > 0).all()
    # refunds and transfers are not income
    assert set(df.loc[df["description"].str.contains("Refund"), "flow_class"]) == {"refund"}
    assert set(df.loc[df["category"] == "Transfer", "flow_class"]) == {"transfer_out"}
    # re-uploading the same file finds only duplicates
    again = build_preview([("sample_transactions.csv", (SAMPLE / "sample_transactions.csv").read_bytes())], None)
    assert again.new_rows == 0 and again.duplicate_rows == loaded.rows_inserted and not again.can_commit


def test_alternative_format_mapping():
    p = build_preview([("alt.csv", (SAMPLE / "alt_format_bank_export.csv").read_bytes())], None)
    f = p.files[0]
    assert f.column_mapping["date"] == "Txn Date" and f.column_mapping["debit_amount"] == "Withdrawal Amt"
    assert p.new_rows == 5 and p.invalid_rows == 0
    flows = {r.description: r.flow_class for r in p.preview_rows}
    assert flows["UPI/REFUND/MYNTRA RETURN"] == "refund"
    assert flows["NEFT SALARY BONUS ACME"] == "income"
    cats = {r.description: r.category for r in p.preview_rows}
    assert cats["UPI/ZOMATO/order 88123"] == "Food"
    res = commit_preview(p.preview_token)
    assert res.rows_inserted == 5


def test_invalid_rows_and_missing_columns():
    bad = b"date,description,amount,type\n2026-12-01,Coffee,abc,DEBIT\nnot-a-date,Tea,10,DEBIT\n2026-12-02,Lunch,200,DEBIT\n2026-12-02,Gift,50,SIDEWAYS\n"
    p = build_preview([("bad.csv", bad)], None)
    assert p.invalid_rows == 3 and p.new_rows == 1
    missing = build_preview([("m.csv", b"foo,bar\n1,2\n")], None)
    assert missing.errors and not missing.can_commit


def test_sign_inferred_when_no_type_column():
    data = b"Date,Details,Amount\n2026-12-01,Salary payroll,50000\n2026-12-02,Uber trip,-300.456\n"
    p = build_preview([("s.csv", data)], None)
    rows = {r.description: r for r in p.preview_rows}
    assert rows["Uber trip"].type == "DEBIT" and rows["Uber trip"].amount == 300.46
    assert rows["Salary payroll"].flow_class == "income"
    assert any("inferred from the amount sign" in w for w in p.warnings)
