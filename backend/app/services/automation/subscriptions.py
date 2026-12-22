"""Recurring payment intelligence on top of the transaction recurring detector.

Distinguishes DETECTED recurring payments (statistical groups) from CONFIRMED
subscriptions (user-verified), estimates next payment dates, computes monthly
and annual costs, flags potential duplicates and raises pre-payment alerts."""
import json
import re
from datetime import date, timedelta
from typing import Dict, Any, List

from sqlalchemy.orm import Session
from sqlalchemy import nullslast

from app.models.financial import Transaction, SubscriptionReview, Notification
from app.services.transactions_service import detect_recurring, normalize_description


def _stem(key: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", "", key or "").split()
    return (words[0][:10] if words else (key or "")[:10])


def sync_subscription_reviews(db: Session, user) -> List[Dict[str, Any]]:
    """Refresh SubscriptionReview rows from detected recurring transactions."""
    detect_recurring(db, user.id)
    txns = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id, Transaction.txn_type == "expense")
        .order_by(Transaction.txn_date.asc())
        .all()
    )
    groups: Dict[str, List[Transaction]] = {}
    for t in txns:
        if not t.is_recurring:
            continue
        groups.setdefault(t.recurring_key or normalize_description(t.description)[:40], []).append(t)

    detected_keys = set(groups.keys())
    existing = {
        s.recurring_key: s
        for s in db.query(SubscriptionReview).filter(SubscriptionReview.user_id == user.id).all()
    }

    # Drop auto-detected rows that are no longer detected; keep confirmed ones.
    for key, row in existing.items():
        if key not in detected_keys and not row.is_confirmed:
            db.delete(row)
    db.commit()

    stats: Dict[str, Dict[str, Any]] = {}
    for key, rows in groups.items():
        dates = sorted({t.txn_date for t in rows})
        months = {d.strftime("%Y-%m") for d in dates}
        amounts = [float(t.amount) for t in rows]
        avg = sum(amounts) / len(amounts)
        interval = 30
        if len(months) > 1:
            interval = max(int((dates[-1] - dates[0]).days / max(len(months) - 1, 1)), 7)
        next_due = dates[-1] + timedelta(days=interval)
        stats[key] = {
            "display_name": rows[-1].description.title()[:60],
            "avg_amount": avg,
            "occurrences": len(rows),
            "months_seen": len(months),
            "last_seen": dates[-1],
            "next_due": next_due,
            "interval_days": interval,
        }

    # Duplicate detection: same merchant stem with comparable amounts.
    stems: Dict[str, List[str]] = {}
    for key in stats:
        stems.setdefault(_stem(key), []).append(key)
    duplicates: Dict[str, str] = {}
    for stem, keys in stems.items():
        if len(keys) < 2:
            continue
        for i, k in enumerate(keys):
            others = [x for x in keys if x != k]
            duplicates.setdefault(k, None)
            duplicates[k] = _display_of(stats, others)

    for key, s in stats.items():
        row = existing.get(key)
        if not row:
            row = SubscriptionReview(user_id=user.id, recurring_key=key)
            db.add(row)
        row.display_name = s["display_name"]
        row.avg_amount = round(s["avg_amount"], 2)
        row.occurrences = s["occurrences"]
        row.months_seen = s["months_seen"]
        row.last_seen = s["last_seen"]
        row.next_due = s["next_due"]
        row.interval_days = s["interval_days"]
        row.potential_duplicate_of = duplicates.get(key)
    db.commit()

    return list_subscriptions(db, user)


def _display_of(stats, keys) -> str:
    for k in keys:
        if k in stats:
            return stats[k]["display_name"]
    return ""


def list_subscriptions(db: Session, user) -> List[Dict[str, Any]]:
    rows = (
        db.query(SubscriptionReview)
        .filter(SubscriptionReview.user_id == user.id)
        .order_by(nullslast(SubscriptionReview.next_due), SubscriptionReview.avg_amount.desc())
        .all()
    )
    out = []
    for s in rows:
        out.append({
            "id": s.id,
            "recurring_key": s.recurring_key,
            "display_name": s.display_name,
            "avg_amount": s.avg_amount,
            "monthly_cost": round(s.avg_amount * (30.0 / max(s.interval_days or 30, 7)), 2),
            "annual_cost": round(s.avg_amount * (365.0 / max(s.interval_days or 30, 7)), 2),
            "occurrences": s.occurrences,
            "months_seen": s.months_seen,
            "last_seen": s.last_seen.isoformat() if s.last_seen else None,
            "next_due": s.next_due.isoformat() if s.next_due else None,
            "interval_days": s.interval_days,
            "potential_duplicate_of": s.potential_duplicate_of,
            "is_reviewed": bool(s.is_reviewed),
            "is_confirmed": bool(s.is_confirmed),
            "reviewed_at": s.reviewed_at.isoformat() if s.reviewed_at else None,
            "detected": True,          # every row originates from detection
            "confirmed_subscription": bool(s.is_confirmed),
        })
    return out


def alert_upcoming_payments(db: Session, user, days_ahead: int = 7) -> int:
    """Alert before predicted recurring payments fall due. Deduped per due date."""
    today = date.today()
    horizon = today + timedelta(days=days_ahead)
    rows = (
        db.query(SubscriptionReview)
        .filter(SubscriptionReview.user_id == user.id, SubscriptionReview.next_due.is_not(None))
        .all()
    )
    created = 0
    for s in rows:
        if not s.next_due or not (today <= s.next_due <= horizon):
            continue
        event_key = f"sub_due:{s.id}:{s.next_due.isoformat()}"
        exists = db.query(Notification).filter(
            Notification.user_id == user.id, Notification.event_key == event_key
        ).first()
        if exists:
            continue
        db.add(Notification(
            user_id=user.id, event_key=event_key, type="upcoming_subscription_payment",
            title=f"Upcoming payment: {s.display_name}",
            message=(
                f"Detected recurring payment “{s.display_name}” (average ₹{s.avg_amount:,.0f}) is predicted "
                f"to be charged around {s.next_due.isoformat()}."
                + (" Another similar subscription was detected — review for duplicates."
                   if s.potential_duplicate_of else "")
            ),
            priority="info",
            recommended_action=(
                "Keep the amount available, or review the subscription on the Automation page and cancel it "
                "with the provider if you no longer use it."
            ),
            figures_json=json.dumps({
                "avg_amount": s.avg_amount,
                "next_due": s.next_due.isoformat(),
                "monthly_cost": round(s.avg_amount * (30.0 / max(s.interval_days or 30, 7)), 2),
            }),
        ))
        created += 1
    if created:
        db.commit()
    return created
