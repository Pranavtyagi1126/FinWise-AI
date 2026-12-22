"""Tests for the transaction intelligence pipeline (CSV → storage)."""
import csv
import io
from datetime import date

from app.services.transactions_service import (
    process_csv, categorize, classify_type, parse_amount, parse_date,
    detect_anomalies, detect_recurring, generate_sample_transactions,
)


class FakeTxn:
    def __init__(self, txn_date, amount, ttype, category="other", description="x", user_id=1):
        self.txn_date = txn_date
        self.amount = amount
        self.txn_type = ttype
        self.category = category
        self.description = description
        self.user_id = user_id
        self.is_anomaly = False
        self.anomaly_reason = None
        self.is_recurring = False
        self.recurring_key = None


def test_categorization_rules():
    assert categorize("Swiggy order dinner", "expense") == "dining"
    assert categorize("Amazon purchase", "expense") == "shopping"
    assert categorize("Monthly Salary Credit", "income") == "salary"
    assert categorize("Random thing", "expense") == "other"


def test_type_classification_from_columns():
    assert classify_type("Whatever", None, 500.0, None) == "expense"
    assert classify_type("Whatever", None, None, 1500.0) == "income"
    assert classify_type("Salary for May", None, None, None) == "income"
    assert classify_type("Tea purchase", None, None, None) == "expense"


def test_amount_and_date_parsing():
    assert parse_amount("1,234.50") == 1234.50
    assert parse_amount("₹ 2,000") == 2000.0
    assert parse_amount("abc") is None
    assert parse_date("2025-03-14") == date(2025, 3, 14)
    assert parse_date("14/03/2025") == date(2025, 3, 14)
    assert parse_date("not-a-date") is None


def test_recurring_detection_needs_multiple_months():
    txns = [
        FakeTxn(date(2025, 1, 5), 199, "expense", description="Netflix Subscription"),
        FakeTxn(date(2025, 2, 5), 199, "expense", description="Netflix Subscription"),
        FakeTxn(date(2025, 3, 5), 199, "expense", description="Netflix Subscription"),
        FakeTxn(date(2025, 2, 9), 640, "expense", description="One-off electronics"),
    ]

    class DB:
        def query(self, *a, **k):
            class Q:
                def filter(self, *a, **k):
                    return self
                def order_by(self, *a, **k):
                    return self
                def all(self):
                    return txns
            return Q()

        def commit(self):
            pass

    suggestions = detect_recurring(DB(), 1)
    flagged = [t for t in txns if t.is_recurring]
    assert {t.description for t in flagged} == {"Netflix Subscription"}
    assert any("Netflix" in s["name"] for s in suggestions)


def test_anomaly_detection_flags_outlier():
    txns = []
    for i in range(5):
        txns.append(FakeTxn(date(2025, 1, i + 1), 400 + i, "expense", category="dining"))
    txns.append(FakeTxn(date(2025, 1, 28), 9500, "expense", category="dining"))

    class DB:
        def query(self, *a, **k):
            class Q:
                def filter(self, *a, **k):
                    return self
                def order_by(self, *a, **k):
                    return self
                def all(self):
                    return txns
            return Q()

        def commit(self):
            pass

    flagged = detect_anomalies(DB(), 1)
    assert flagged == 1
    outlier = txns[-1]
    assert outlier.is_anomaly is True
    assert outlier.anomaly_reason and ("₹" in outlier.anomaly_reason or "category" in outlier.anomaly_reason.lower())


def test_sample_generation_spans_months_and_is_labelled():
    rows = generate_sample_transactions(42)
    assert len(rows) > 50
    months = {t.txn_date.strftime("%Y-%m") for t in rows}
    assert len(months) >= 7
    assert all(t.source == "sample" for t in rows)
    assert all(t.user_id == 42 for t in rows)


def _csv_bytes(rows, header=("date", "description", "amount", "type")):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue().encode()


def test_process_csv_rejects_bad_inputs():
    assert process_csv(None, 1, "statement.pdf", b"x")["ok"] is False
    assert process_csv(None, 1, "data.csv", b"")["ok"] is False
    assert process_csv(None, 1, "data.csv", b"\xff\xfe\x00bad")["ok"] is False


def test_process_csv_validates_rows(monkeypatch):
    captured = {}

    class FakeDB:
        def add_all(self, rows):
            captured["rows"] = list(rows)

        def commit(self):
            pass

        def query(self, *a, **k):
            class Q:
                def filter(self, *a, **k):
                    return self
                def all(self):
                    return []
            return Q()

    monkeypatch.setattr("app.services.transactions_service.detect_anomalies", lambda db, uid: 0)
    monkeypatch.setattr("app.services.transactions_service.detect_recurring", lambda db, uid: [])

    content = _csv_bytes([
        ("2025-03-01", "Swiggy order", "540", "debit"),
        ("bad-date", "Broken row", "100", "debit"),
        ("2025-03-02", "Salary credit", "52000", "credit"),
        ("2025-03-01", "Swiggy order", "540", "debit"),  # duplicate
    ])
    report = process_csv(FakeDB(), 7, "statement.csv", content)
    assert report["ok"] is True
    assert report["imported"] == 2
    assert report["duplicates_skipped"] == 1
    assert report["error_count"] == 1
    types = {t.txn_type for t in captured["rows"]}
    assert types == {"income", "expense"}
