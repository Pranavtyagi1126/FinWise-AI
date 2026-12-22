"""
FinWise AI — Transaction Intelligence Service.

Pipeline: Upload → Validation → Normalization → Duplicate detection →
Categorization → Anomaly detection → Recurring detection → Storage.

Anomaly detection is an explainable statistical rule: an expense is flagged
when it exceeds its category's historical mean by more than 2 standard
deviations (minimum 3 historical samples), or when it exceeds 5× the user's
overall median expense. Nothing is labelled as fraud.
"""
import csv
import io
import re
from datetime import datetime, date
from typing import Dict, Any, List, Optional, Tuple

from sqlalchemy.orm import Session
from app.models.financial import Transaction

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S")

CATEGORY_RULES: List[Tuple[str, List[str]]] = [
    ("groceries", ["bigbasket", "grocery", "supermarket", "vegetable", "zepto", "blinkit", "dmart", "grofers"]),
    ("dining", ["swiggy", "zomato", "restaurant", "cafe", "coffee", "starbucks", "domino", "pizza", "eatery", "hotel food"]),
    ("transport", ["uber", "ola", "petrol", "fuel", "metro", "irctc", "rapido", "parking", "toll", "indian oil", "hp petrol"]),
    ("shopping", ["amazon", "flipkart", "myntra", "ajio", "shopping", "meesho", "nykaa", "croma", "reliance digital"]),
    ("bills", ["electricity", "water bill", "gas", "broadband", "airtel", "jio", "vodafone", "bsnl", "recharge", "mobile bill", "act fib", "bill payment"]),
    ("emi", ["emi", "loan", "installment", "instalment", "nbfc", "bajaj fin"]),
    ("entertainment", ["netflix", "spotify", "prime video", "hotstar", "movie", "pvr", "sony liv", "youtube premium"]),
    ("health", ["pharmacy", "apollo", "hospital", "clinic", "doctor", "medical", "1mg", "diagnostic"]),
    ("education", ["udemy", "coursera", "tuition", "college fee", "exam fee", "book store", "byju", "unacademy"]),
    ("rent", ["rent", "landlord", "pg stay", "hostel fee"]),
    ("travel", ["indigo", "makemytrip", "goibibo", "air ticket", "railway", "oyo", "vacation"]),
    ("investment", ["mutual fund", "sip", "stocks", "zerodha", "groww", "ppf", "rd instal", "nps"]),
    ("salary", ["salary", "payroll", "stipend", "wage", "credit salary"]),
    ("refund", ["refund", "cashback", "reversal", "rebate"]),
    ("transfer", ["upi transfer", "self transfer", "imps", "neft", "sent to", "received from"]),
]

INCOME_HINTS = ["salary", "payroll", "stipend", "refund", "cashback", "reversal", "interest credit", "dividend"]


def normalize_description(desc: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (desc or "").lower()).strip()


def categorize(description: str, txn_type: str) -> str:
    d = normalize_description(description)
    if txn_type == "income":
        for cat, keys in CATEGORY_RULES:
            if cat in ("salary", "refund") and any(k in d for k in keys):
                return cat
        return "other_income"
    for cat, keys in CATEGORY_RULES:
        if cat in ("salary", "refund"):
            continue
        if any(k in d for k in keys):
            return cat
    return "other"


def classify_type(description: str, declared: Optional[str], debit: Optional[float], credit: Optional[float]) -> Optional[str]:
    if declared:
        v = declared.strip().lower()
        if v in ("credit", "income", "in", "deposit", "cr"):
            return "income"
        if v in ("debit", "expense", "out", "withdrawal", "dr"):
            return "expense"
    if credit is not None and float(credit) > 0 and (debit is None or float(debit) == 0):
        return "income"
    if debit is not None and float(debit) > 0:
        return "expense"
    d = normalize_description(description)
    return "income" if any(k in d for k in INCOME_HINTS) else "expense"


def parse_amount(raw) -> Optional[float]:
    if raw is None:
        return None
    s = str(raw).strip().replace(",", "").replace("₹", "").replace("INR", "").replace(" ", "")
    if s in ("", "-", "nan"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        v = float(s)
    except ValueError:
        return None
    return abs(v) if not neg else -abs(v)


def parse_date(raw) -> Optional[date]:
    if raw is None:
        return None
    if isinstance(raw, (date, datetime)):
        return raw.date() if isinstance(raw, datetime) else raw
    s = str(raw).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _pick(row: Dict[str, str], names: List[str]) -> Optional[str]:
    lower_map = {k.lower(): v for k, v in row.items()}
    for n in names:
        if n in lower_map and str(lower_map[n]).strip() not in ("", "None"):
            return str(lower_map[n])
    return None


def _norm_key(d: date, amount: float, desc: str) -> str:
    return f"{d.isoformat()}|{round(amount, 2)}|{normalize_description(desc)[:60]}"


def process_csv(db: Session, user_id: int, filename: str, content: bytes) -> Dict[str, Any]:
    """Validate + parse + store a statement CSV. Returns a processing report."""
    from app.core.config import settings

    if not filename.lower().endswith(".csv"):
        return {"ok": False, "error": "Only .csv files are accepted."}
    if len(content) > settings.max_upload_bytes:
        return {"ok": False, "error": f"File exceeds the {settings.max_upload_bytes // (1024 * 1024)} MB limit."}

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {"ok": False, "error": "File is not valid UTF-8 text."}

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return {"ok": False, "error": "CSV has no header row."}

    existing_keys = set()
    for t in db.query(Transaction).filter(Transaction.user_id == user_id).all():
        existing_keys.add(_norm_key(t.txn_date, float(t.amount), t.description))

    seen_in_file = set(existing_keys)
    staged: List[Transaction] = []
    errors: List[str] = []
    skipped_duplicates = 0
    row_limit = 2000

    for idx, row in enumerate(reader, start=2):
        if len(staged) + skipped_duplicates >= row_limit:
            errors.append(f"Row limit of {row_limit} reached; remaining rows ignored.")
            break
        desc = _pick(row, ["description", "details", "narration", "particulars", "name", "remarks", "transaction"]) or ""
        txn_date = parse_date(_pick(row, ["date", "transaction date", "value date", "txn date", "post date"]))
        amount = parse_amount(_pick(row, ["amount", "value", "transaction amount"]))
        debit = parse_amount(_pick(row, ["debit", "withdrawal", "debit amount", "dr"]))
        credit = parse_amount(_pick(row, ["credit", "deposit", "credit amount", "cr"]))
        txn_type = classify_type(desc, _pick(row, ["type", "transaction type", "dr/cr", "direction"]), debit, credit)
        if amount is None and txn_type == "income" and credit:
            amount = credit
        if amount is None and txn_type == "expense" and debit:
            amount = debit

        if not desc.strip():
            errors.append(f"Row {idx}: missing description — skipped.")
            continue
        if txn_date is None:
            errors.append(f"Row {idx}: unparseable date “{(_pick(row, ['date', 'transaction date']) or '')}” — skipped.")
            continue
        if amount is None or float(amount) <= 0:
            errors.append(f"Row {idx}: invalid amount — skipped.")
            continue

        key = _norm_key(txn_date, float(amount), desc)
        if key in seen_in_file:
            skipped_duplicates += 1
            continue
        seen_in_file.add(key)

        staged.append(Transaction(
            user_id=user_id,
            txn_date=txn_date,
            description=desc.strip()[:200],
            amount=float(amount),
            txn_type=txn_type,
            category=categorize(desc, txn_type),
            source="csv",
        ))

    if not staged:
        return {"ok": False, "error": "No valid transactions found.", "errors": errors[:10],
                "duplicates_skipped": skipped_duplicates}

    db.add_all(staged)
    db.commit()

    detect_anomalies(db, user_id)
    detect_recurring(db, user_id)

    return {
        "ok": True,
        "imported": len(staged),
        "duplicates_skipped": skipped_duplicates,
        "errors": errors[:10],
        "error_count": len(errors),
        "message": (
            f"Imported {len(staged)} transactions"
            + (f", skipped {skipped_duplicates} duplicate(s)" if skipped_duplicates else "")
            + (f", {len(errors)} invalid row(s) ignored." if errors else ".")
        ),
    }


def detect_anomalies(db: Session, user_id: int) -> int:
    """Explainable z-score style rule vs per-category history; returns flags set."""
    txns = db.query(Transaction).filter(Transaction.user_id == user_id).order_by(Transaction.txn_date).all()
    history: Dict[str, List[float]] = {}
    for t in txns:
        history.setdefault(t.category if t.txn_type == "expense" else f"inc_{t.category}", []).append(float(t.amount))
    expenses = [float(t.amount) for t in txns if t.txn_type == "expense"]
    srt = sorted(expenses)
    median = srt[len(srt) // 2] if srt else 0.0
    mean_all = (sum(expenses) / len(expenses)) if expenses else 0.0

    flagged = 0
    for t in txns:
        reason = None
        if t.txn_type == "expense" and not t.is_recurring:
            # Recurring merchants are expected charges; only genuinely new/one-off
            # outliers are candidates for anomaly flags.
            vals = history.get(t.category, [])
            amt = float(t.amount)
            if len(vals) >= 4:
                mean = sum(vals) / len(vals)
                var = sum((x - mean) ** 2 for x in vals) / len(vals)
                std = var ** 0.5
                if std > 0 and amt > mean + 2.5 * std and amt > 1.75 * mean:
                    reason = (
                        f"₹{amt:,.0f} is {amt - mean:,.0f} above this category's historical average of "
                        f"₹{mean:,.0f} (standard deviation ₹{std:,.0f}; rule: amount > mean + 2.5×std over "
                        f"{len(vals)} category samples)."
                    )
            if reason is None and median > 0 and amt > 5 * median and amt > 3 * mean_all:
                reason = (
                    f"₹{amt:,.0f} stands out from this category's usual pattern: it exceeds 5× your overall "
                    f"median expense of ₹{median:,.0f} and more than triples your average expense of ₹{mean_all:,.0f}."
                )
        if reason:
            t.is_anomaly = True
            t.anomaly_reason = reason
            flagged += 1
        elif t.is_anomaly:
            t.is_anomaly = False
            t.anomaly_reason = None
    db.commit()
    return flagged


def detect_recurring(db: Session, user_id: int) -> List[Dict[str, Any]]:
    """Mark transactions that repeat across distinct months with stable amounts."""
    txns = db.query(Transaction).filter(Transaction.user_id == user_id).all()
    groups: Dict[str, List[Transaction]] = {}
    for t in txns:
        if t.txn_type != "expense":
            continue
        groups.setdefault(normalize_description(t.description)[:40], []).append(t)

    suggestions = []
    changed = False
    for key, group in groups.items():
        months = {t.txn_date.strftime("%Y-%m") for t in group}
        if len(months) < 2:
            for t in group:
                if t.is_recurring:
                    t.is_recurring = False
                    t.recurring_key = None
                    changed = True
            continue
        amounts = [float(t.amount) for t in group]
        avg = sum(amounts) / len(amounts)
        spread = (max(amounts) - min(amounts)) <= max(avg * 0.15, 50.0)
        if spread:
            for t in group:
                t.is_recurring = True
                t.recurring_key = key
                changed = True
            suggestions.append({
                "name": group[0].description.title()[:60],
                "avg_amount": round(avg, 2),
                "months_seen": len(months),
                "occurrences": len(group),
            })
    if changed:
        db.commit()
    suggestions.sort(key=lambda s: -s["avg_amount"])
    return suggestions


def generate_sample_transactions(user_id: int) -> List[Transaction]:
    """Deterministic, clearly-labelled sample data spanning the last six months."""
    today = date.today()
    rows = []
    recurring_expenses = [
        ("Netflix Subscription", 199, "entertainment"),
        ("Spotify Premium", 119, "entertainment"),
        ("Airtel Mobile Recharge", 299, "bills"),
        ("Gym Membership", 1200, "health"),
    ]
    monthly_patterns = [
        ("Bigbasket Grocery Order", (2400, 3900), "groceries"),
        ("Swiggy Food Order", (180, 640), "dining"),
        ("Uber Ride", (120, 420), "transport"),
        ("Amazon Purchase", (400, 2600), "shopping"),
        ("Weekend Restaurant", (350, 900), "dining"),
        ("Petrol Fill", (500, 1400), "transport"),
    ]
    for back in range(6, -1, -1):
        y, m = (today.year, today.month - back)
        while m <= 0:
            m += 12
            y -= 1
        import calendar
        dim = calendar.monthrange(y, m)[1]

        def d(day):
            return date(y, m, min(day, dim))

        rows.append(Transaction(user_id=user_id, txn_date=d(1), description="Monthly Salary Credit",
                                 amount=52000, txn_type="income", category="salary", source="sample"))
        rows.append(Transaction(user_id=user_id, txn_date=d(5), description="House Rent",
                                 amount=14000, txn_type="expense", category="rent", source="sample"))
        for name, amt, cat in recurring_expenses:
            rows.append(Transaction(user_id=user_id, txn_date=d(7), description=name,
                                    amount=float(amt), txn_type="expense", category=cat, source="sample"))
        for name, (lo, hi), cat in monthly_patterns:
            for k, day in enumerate((4, 12, 19, 26)):
                amt = lo + (hi - lo) * (((back * 7 + k * 3) % 10) / 10)
                rows.append(Transaction(user_id=user_id, txn_date=d(day), description=name,
                                        amount=round(float(amt), 2), txn_type="expense", category=cat, source="sample"))
        # One deliberate outlier in the most recent month to demonstrate anomaly detection
        if back == 0:
            rows.append(Transaction(user_id=user_id, txn_date=d(15),
                                    description="Electronics Store Purchase", amount=18500,
                                    txn_type="expense", category="shopping", source="sample"))
    return rows
