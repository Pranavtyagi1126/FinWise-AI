"""Automated weekly/monthly report generation, persisted for the Reports page.

Reports are recomputed from live data whenever they are due and diffed against
the previously stored period so users see real changes, not static summaries."""
import json
from datetime import date, timedelta, datetime
from typing import Dict, Any, Optional

from sqlalchemy.orm import Session

from app.models.financial import Transaction, GeneratedReport, Notification, RiskAssessment
from app.services.calculator import calculate_base_surplus
from app.services.health import health_score_from_user
from app.services.risk import build_risk_assessment
from app.services.recommendations import generate_recommendations


def _period_bounds(period_type: str) -> tuple:
    """Return (start, end, period_key) for the most recently COMPLETED period."""
    today = date.today()
    if period_type == "weekly":
        end = today - timedelta(days=today.weekday() + 1)   # previous Sunday
        start = end - timedelta(days=6)
        iso = end.isocalendar()
        return start, end, f"{iso[0]}-W{iso[1]:02d}"
    start = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    end = today.replace(day=1) - timedelta(days=1)
    return start, end, end.strftime("%Y-%m")


def _previous_period_key(period_type: str, period_key: str) -> Optional[str]:
    if period_type == "weekly":
        year, week = int(period_key.split("-W")[0]), int(period_key.split("-W")[1])
        try:
            ref = date.fromisocalendar(year, week, 1)
        except ValueError:
            return None
        prev = ref - timedelta(days=7)
        iso = prev.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"
    year, month = int(period_key.split("-")[0]), int(period_key.split("-")[1])
    if month == 1:
        return f"{year - 1}-12"
    return f"{year}-{month - 1:02d}"


def build_report_payload(db: Session, user, period_type: str, start: date, end: date) -> Dict[str, Any]:
    txns = db.query(Transaction).filter(Transaction.user_id == user.id).all()
    in_period = [t for t in txns if start <= t.txn_date <= end]
    income = sum(float(t.amount) for t in in_period if t.txn_type == "income")
    expenses = sum(float(t.amount) for t in in_period if t.txn_type == "expense")
    categories = {}
    for t in in_period:
        if t.txn_type == "expense":
            categories[t.category] = categories.get(t.category, 0.0) + float(t.amount)
    top_categories = sorted(categories.items(), key=lambda kv: -kv[1])[:8]

    profile = user.financial_profile
    commitments_total = sum(c.amount for c in user.commitments)
    surplus = calculate_base_surplus(
        profile.monthly_income, profile.fixed_expenses, commitments_total
    ) if profile else 0.0
    health = health_score_from_user(user)
    emi_total = sum(c.amount for c in user.commitments if c.category == "emi")
    risk = build_risk_assessment(
        profile.monthly_income if profile else 0, profile.fixed_expenses if profile else 0,
        commitments_total, profile.current_savings if profile else 0,
        profile.minimum_buffer if profile else 0,
        [{"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount,
          "monthly_contribution": g.monthly_contribution} for g in user.savings_goals if g.is_active],
        health.get("score"), emi_total=emi_total,
    )
    recommendations = generate_recommendations(
        profile.monthly_income, profile.fixed_expenses, commitments_total,
        profile.current_savings,
        [{"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount,
          "monthly_contribution": g.monthly_contribution} for g in user.savings_goals if g.is_active],
        categories, risk.get("priority_order", []),
    ) if profile else []

    # Savings progress: contributions recorded inside the period per goal
    contribution_rows = [c for c in getattr(user, "savings_contributions", [])
                          if c.created_at and start <= c.created_at.date() <= end]
    contributions_total = sum(float(c.amount) for c in contribution_rows)

    return {
        "period": {"type": period_type, "start": start.isoformat(), "end": end.isoformat(), "key": None},
        "income": round(income, 2),
        "expenses": round(expenses, 2),
        "net": round(income - expenses, 2),
        "transaction_count": len(in_period),
        "top_categories": [{"category": c, "total": round(v, 2)} for c, v in top_categories],
        "savings_progress": {
            "contributions_in_period": round(contributions_total, 2),
            "goals": [
                {"name": g.name,
                 "progress_pct": round(min(100.0, (g.current_amount / g.target_amount * 100) if g.target_amount else 0), 1),
                 "current_amount": g.current_amount, "target_amount": g.target_amount}
                for g in user.savings_goals if g.is_active
            ],
            "monthly_surplus": round(surplus, 2),
        },
        "health": {"score": health.get("score"), "classification": health.get("classification")},
        "risk": {"classification": risk.get("classification"),
                 "indicator_count": risk.get("indicator_count"),
                 "detected": [i["title"] for i in risk.get("indicators", []) if i.get("status") != "ok"]},
        "recommendations": [
            {"title": r["title"], "priority": r["priority"], "estimated_impact": r["estimated_impact"]}
            for r in recommendations[:3]
        ],
        "changes_vs_previous_period": None,
        "generated_at": datetime.utcnow().isoformat(),
    }


def generate_period_report(db: Session, user, period_type: str, force: bool = False) -> Dict[str, Any]:
    """Create (or fetch) the stored report for the latest completed period."""
    if period_type not in ("weekly", "monthly"):
        raise ValueError("period_type must be weekly or monthly")
    start, end, key = _period_bounds(period_type)

    existing = db.query(GeneratedReport).filter(
        GeneratedReport.user_id == user.id,
        GeneratedReport.period_type == period_type,
        GeneratedReport.period_key == key,
    ).first()
    if existing and not force:
        return {"created": False, "report": _serialized(existing)}

    payload = build_report_payload(db, user, period_type, start, end)

    prev_key = _previous_period_key(period_type, key)
    prev_row = db.query(GeneratedReport).filter(
        GeneratedReport.user_id == user.id,
        GeneratedReport.period_type == period_type,
        GeneratedReport.period_key == prev_key,
    ).first() if prev_key else None
    if prev_row:
        try:
            prev = json.loads(prev_row.payload_json)
        except Exception:
            prev = {}
        payload["changes_vs_previous_period"] = {
            "previous_period": prev_key,
            "income_change": round(payload["income"] - prev.get("income", 0.0), 2),
            "expense_change": round(payload["expenses"] - prev.get("expenses", 0.0), 2),
            "net_change": round(payload["net"] - prev.get("net", 0.0), 2),
            "health_score_change": (
                (payload["health"]["score"] - prev.get("health", {}).get("score"))
                if payload["health"]["score"] is not None and prev.get("health", {}).get("score") is not None
                else None
            ),
        }
    payload["period"]["key"] = key

    if existing and force:
        existing.payload_json = json.dumps(payload, default=str)
        existing.created_at = datetime.utcnow()
        row = existing
    else:
        row = GeneratedReport(user_id=user.id, period_type=period_type,
                              period_key=key, payload_json=json.dumps(payload, default=str))
        db.add(row)

    event_key = f"auto_report:{period_type}:{key}"
    if not db.query(Notification).filter(
        Notification.user_id == user.id, Notification.event_key == event_key
    ).first():
        db.add(Notification(
            user_id=user.id, event_key=event_key, type="automated_report",
            title=f"{period_type.title()} financial summary ready ({key})",
            message=(f"Income ₹{payload['income']:,.0f}, expenses ₹{payload['expenses']:,.0f}, "
                     f"net ₹{payload['net']:,.0f}. Full breakdown with changes vs the previous period is "
                     f"available on the Reports page."),
            priority="info",
            recommended_action="Open Reports → Automated reports to review the saved summary.",
            figures_json=json.dumps({"income": payload["income"], "expenses": payload["expenses"],
                                     "net": payload["net"]}),
        ))
    db.commit()
    return {"created": True, "report": _serialized(row)}


def _serialized(row: GeneratedReport) -> Dict[str, Any]:
    try:
        payload = json.loads(row.payload_json)
    except Exception:
        payload = {}
    return {
        "id": row.id,
        "period_type": row.period_type,
        "period_key": row.period_key,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "payload": payload,
    }


def list_reports(db: Session, user) -> list:
    rows = (
        db.query(GeneratedReport)
        .filter(GeneratedReport.user_id == user.id)
        .order_by(GeneratedReport.created_at.desc())
        .limit(30)
        .all()
    )
    return [_serialized(r) for r in rows]
