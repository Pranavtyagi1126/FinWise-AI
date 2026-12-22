"""Transaction intelligence endpoints — upload, browse, summarise, sample data."""
import json
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.database.database import get_db
from app.models.user import User
from app.models.financial import Transaction
from app.routers.deps import get_current_user
from app.services.transactions_service import (
    process_csv, detect_recurring, generate_sample_transactions,
)
from app.services.forecasting import monthly_aggregates
from app.services.automation import run_event
from app.schemas.transactions import (
    TransactionListOut, TransactionsSummaryOut, UploadReport, SampleDataReport,
)
from app.core.audit import log_event

router = APIRouter(prefix="/api/v1/transactions", tags=["transactions"])


def _serialize(t: Transaction) -> dict:
    return {
        "id": t.id,
        "txn_date": t.txn_date,
        "description": t.description,
        "amount": t.amount,
        "txn_type": t.txn_type,
        "category": t.category,
        "source": t.source,
        "is_recurring": bool(t.is_recurring),
        "is_anomaly": bool(t.is_anomaly),
        "anomaly_reason": t.anomaly_reason,
    }


@router.post("/upload", response_model=UploadReport)
async def upload_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        return UploadReport(ok=False, error="Only .csv files are accepted.", message="Upload rejected.")
    content = await file.read()
    if len(content) == 0:
        return UploadReport(ok=False, error="Uploaded file is empty.", message="Upload rejected.")
    report = process_csv(db, current_user.id, file.filename, content)
    if report.get("ok"):
        log_event(db, "csv_upload", f"Imported {report['imported']} transactions from {file.filename}",
                  user_id=current_user.id)
        # Event-driven automation: rules subscribed to imports run immediately.
        run_event(db, current_user, "transaction_imported",
                  event_key=f"csv:{file.filename}:{len(content)}:{report['imported']}")
    return UploadReport(
        ok=report.get("ok", False),
        imported=report.get("imported", 0),
        duplicates_skipped=report.get("duplicates_skipped", 0),
        error_count=report.get("error_count", 0),
        errors=report.get("errors", []),
        error=report.get("error"),
        message=report.get("message", ""),
    )


@router.get("", response_model=TransactionListOut)
def list_transactions(
    month: Optional[str] = Query(None, description="YYYY-MM filter"),
    txn_type: Optional[str] = Query(None, description="income | expense"),
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    flag: Optional[str] = Query(None, description="anomaly | recurring"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Transaction).filter(Transaction.user_id == current_user.id)
    if month:
        q = q.filter(Transaction.txn_date.startswith(month))
    if txn_type in ("income", "expense"):
        q = q.filter(Transaction.txn_type == txn_type)
    if category:
        q = q.filter(Transaction.category == category)
    if search:
        q = q.filter(Transaction.description.ilike(f"%{search}%"))
    if flag == "anomaly":
        q = q.filter(Transaction.is_anomaly.is_(True))
    if flag == "recurring":
        q = q.filter(Transaction.is_recurring.is_(True))
    total = q.count()
    rows = (
        q.order_by(Transaction.txn_date.desc(), Transaction.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return TransactionListOut(
        items=[_serialize(t) for t in rows], total=total, page=page, page_size=page_size,
    )


@router.get("/summary", response_model=TransactionsSummaryOut)
def transactions_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    txns = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id)
        .order_by(Transaction.txn_date.asc())
        .all()
    )
    cats = {}
    for t in txns:
        if t.txn_type == "expense":
            entry = cats.setdefault(t.category, {"category": t.category, "total": 0.0, "count": 0})
            entry["total"] += float(t.amount)
            entry["count"] += 1
    categories = sorted(cats.values(), key=lambda c: -c["total"])
    anomalies = [_serialize(t) for t in txns if t.is_anomaly]
    suggestions = detect_recurring(db, current_user.id)
    return TransactionsSummaryOut(
        totals={
            "income": round(sum(t.amount for t in txns if t.txn_type == "income"), 2),
            "expense": round(sum(t.amount for t in txns if t.txn_type == "expense"), 2),
            "net": round(sum((t.amount if t.txn_type == "income" else -t.amount) for t in txns), 2),
            "count": float(len(txns)),
        },
        categories=categories,
        monthly=monthly_aggregates(txns),
        anomalies=anomalies,
        recurring_suggestions=suggestions,
        count=len(txns),
    )


@router.post("/sample", response_model=SampleDataReport)
def load_sample_data(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    existing = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id, Transaction.source == "sample")
        .count()
    )
    if existing > 0:
        return SampleDataReport(ok=False, created=0,
                                message="Sample data already loaded. Clear transactions first to regenerate.")
    rows = generate_sample_transactions(current_user.id)
    db.add_all(rows)
    db.commit()
    from app.services.transactions_service import detect_anomalies
    detect_anomalies(db, current_user.id)
    detect_recurring(db, current_user.id)
    log_event(db, "sample_data_loaded", f"Loaded {len(rows)} sample transactions", user_id=current_user.id)
    run_event(db, current_user, "transaction_imported", event_key=f"sample:{len(rows)}")
    return SampleDataReport(
        ok=True, created=len(rows),
        message=(f"Created {len(rows)} clearly-labelled sample transactions spanning seven months, "
                 f"including recurring payments and one deliberate anomaly so the intelligence "
                 f"pipeline can be demonstrated. Sample rows are marked source='sample' and can be removed "
                 f"at any time from this page."),
    )


@router.delete("/all", status_code=204)
def clear_transactions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    db.query(Transaction).filter(Transaction.user_id == current_user.id).delete()
    db.commit()
    run_event(db, current_user, "transactions_cleared", event_key=None)
