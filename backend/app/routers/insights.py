"""
Intelligence endpoints: dashboard summary bundle, health score, risk engine,
recommendations and analytics.
"""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from app.database.database import get_db
from app.models.user import User
from app.models.financial import Transaction, RiskAssessment
from app.routers.deps import get_current_user
from app.services.health import health_score_from_user
from app.services.risk import build_risk_assessment
from app.services.recommendations import generate_recommendations
from app.services.forecasting import build_analytics, monthly_aggregates
from app.services.calculator import calculate_base_surplus, months_to_goal
from app.services.alerts_service import refresh_alerts
from app.models.financial import Notification
from app.schemas.intelligence import (
    InsightsSummaryOut, HealthScoreOut, RiskAssessmentOut, RecommendationOut,
    UpcomingObligation, GoalProgress, EmergencyFundOut,
)
import json

router = APIRouter(prefix="/api/v1/insights", tags=["insights"])


def _goals_payload(user) -> List[dict]:
    out = []
    for g in user.savings_goals:
        if not g.is_active:
            continue
        remaining = max(g.target_amount - g.current_amount, 0.0)
        pct = min(100.0, (g.current_amount / g.target_amount * 100) if g.target_amount else 0.0)
        m = months_to_goal(g.target_amount, g.current_amount, g.monthly_contribution) if g.monthly_contribution > 0 else None
        projected = None
        if m is not None:
            from datetime import timedelta
            projected = date.today() + timedelta(days=float(m) * 30)
        out.append({
            "id": g.id, "name": g.name,
            "target_amount": g.target_amount, "current_amount": g.current_amount,
            "monthly_contribution": g.monthly_contribution,
            "target_date": g.target_date.isoformat() if g.target_date else None,
            "progress_pct": round(pct, 1),
            "required_monthly": None,
            "months_to_complete": m,
            "projected_completion": projected.isoformat() if projected else None,
        })
    return out


def _category_totals(db: Session, user_id: int):
    txns = db.query(Transaction).filter(Transaction.user_id == user_id).all()
    totals = {}
    for t in txns:
        if t.txn_type == "expense":
            totals[t.category] = totals.get(t.category, 0.0) + float(t.amount)
    return totals, txns


def _risk_for(user) -> dict:
    profile = user.financial_profile
    commitments_total = sum(c.amount for c in user.commitments)
    emi_total = sum(c.amount for c in user.commitments if c.category == "emi")
    goals = [
        {"name": g.name, "target_amount": g.target_amount,
         "current_amount": g.current_amount, "monthly_contribution": g.monthly_contribution}
        for g in user.savings_goals if g.is_active
    ]
    health = health_score_from_user(user)
    if not profile:
        return build_risk_assessment(0, 0, 0, 0, 0, goals, None)
    return build_risk_assessment(
        profile.monthly_income, profile.fixed_expenses, commitments_total,
        profile.current_savings, profile.minimum_buffer, goals,
        health.get("score"), emi_total=emi_total,
    )


def _snapshot_health(db: Session, user, health: dict) -> None:
    """Persist a health-score snapshot (used for history and change alerts)."""
    if health.get("score") is None or not user.financial_profile:
        return
    last = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.user_id == user.id)
        .order_by(RiskAssessment.created_at.desc())
        .first()
    )
    if last and last.score == health["score"]:
        return
    db.add(RiskAssessment(
        user_id=user.id,
        score=health["score"],
        classification=health["classification"],
        factors_json=json.dumps(health.get("factors", [])),
    ))
    db.commit()


@router.get("/summary", response_model=InsightsSummaryOut)
def insights_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user = current_user
    profile = user.financial_profile
    health = health_score_from_user(user)
    risk = _risk_for(user)

    commitments_total = sum(c.amount for c in user.commitments)
    monthly_expenses = (profile.fixed_expenses + commitments_total) if profile else 0.0
    surplus = calculate_base_surplus(
        profile.monthly_income, profile.fixed_expenses, commitments_total
    ) if profile else 0.0

    cat_totals, txns = _category_totals(db, user.id)
    analytics = {}
    if profile:
        analytics = build_analytics(
            txns, profile.monthly_income, profile.fixed_expenses, commitments_total,
            profile.current_savings,
            [{"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount,
              "monthly_contribution": g.monthly_contribution} for g in user.savings_goals if g.is_active],
        )

    essentials = monthly_expenses
    emergency = None
    if profile:
        target = essentials * 6
        gap = max(target - profile.current_savings, 0.0)
        months_to_target = (gap / surplus) if (surplus > 0 and gap > 0) else (0.0 if gap == 0 else None)
        emergency = {
            "target_amount": round(target, 2),
            "current_amount": profile.current_savings,
            "funding_gap": round(gap, 2),
            "required_monthly_contribution": round(gap / 12, 2) if gap > 0 else 0.0,
            "estimated_months_to_target": months_to_target,
            "explanation": (
                "Target = 6 × essential monthly outflow. Gap divides by surplus for the months-to-target estimate."
            ),
        }

    recommendations = []
    if profile:
        recommendations = generate_recommendations(
            profile.monthly_income, profile.fixed_expenses, commitments_total,
            profile.current_savings,
            [{"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount,
              "monthly_contribution": g.monthly_contribution} for g in user.savings_goals if g.is_active],
            cat_totals,
            [i for i in risk.get("priority_order", [])],
        )

    # Transaction summary block (real rows only)
    monthly_rows = monthly_aggregates(txns)
    txn_summary = {
        "count": len(txns),
        "total_expense": round(sum(t.amount for t in txns if t.txn_type == "expense"), 2),
        "total_income": round(sum(t.amount for t in txns if t.txn_type == "income"), 2),
        "anomaly_count": sum(1 for t in txns if t.is_anomaly),
        "recurring_count": sum(1 for t in txns if t.is_recurring),
        "sample_data": sum(1 for t in txns if t.source == "sample") > 0,
        "monthly": monthly_rows,
        "top_categories": dict(sorted(cat_totals.items(), key=lambda kv: -kv[1])[:6]),
    }

    refresh_alerts(db, user)
    unread = db.query(Notification).filter(
        Notification.user_id == user.id, Notification.is_read.is_(False)
    ).count()

    _snapshot_health(db, user, health)

    return InsightsSummaryOut(
        profile_ready=profile is not None,
        monthly_income=profile.monthly_income if profile else 0.0,
        monthly_expenses=monthly_expenses,
        monthly_surplus=surplus,
        current_savings=profile.current_savings if profile else 0.0,
        savings_rate_pct=health.get("savings_rate_pct") or 0.0,
        total_commitments=commitments_total,
        upcoming_obligations=[
            UpcomingObligation(name=c.name, amount=c.amount, category=c.category)
            for c in user.commitments
        ],
        emergency_fund=emergency,
        health=health,
        risk=risk,
        goals=[GoalProgress(**g) for g in _goals_payload(user)],
        recommendations=recommendations,
        transaction_summary=txn_summary,
        analytics=analytics,
        unread_alerts=unread,
    )


@router.get("/health-score", response_model=HealthScoreOut)
def health_score(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    health = health_score_from_user(current_user)
    _snapshot_health(db, current_user, health)
    return health


@router.get("/risk", response_model=RiskAssessmentOut)
def risk_endpoint(current_user: User = Depends(get_current_user)):
    return _risk_for(current_user)


@router.get("/recommendations", response_model=List[RecommendationOut])
def recommendations_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = current_user.financial_profile
    if not profile:
        raise HTTPException(status_code=400, detail="Set up your financial profile first.")
    commitments_total = sum(c.amount for c in current_user.commitments)
    risk = _risk_for(current_user)
    cat_totals, _ = _category_totals(db, current_user.id)
    return generate_recommendations(
        profile.monthly_income, profile.fixed_expenses, commitments_total,
        profile.current_savings,
        [{"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount,
          "monthly_contribution": g.monthly_contribution} for g in current_user.savings_goals if g.is_active],
        cat_totals,
        risk.get("priority_order", []),
    )


@router.get("/analytics")
def analytics_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = current_user.financial_profile
    if not profile:
        raise HTTPException(status_code=400, detail="Set up your financial profile first.")
    commitments_total = sum(c.amount for c in current_user.commitments)
    _, txns = _category_totals(db, current_user.id)
    return build_analytics(
        txns, profile.monthly_income, profile.fixed_expenses, commitments_total,
        profile.current_savings,
        [{"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount,
          "monthly_contribution": g.monthly_contribution} for g in current_user.savings_goals if g.is_active],
    )


@router.get("/health-history")
def health_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.user_id == current_user.id)
        .order_by(RiskAssessment.created_at.asc())
        .all()
    )
    return [
        {"id": r.id, "score": r.score, "classification": r.classification,
         "created_at": r.created_at.isoformat() if r.created_at else None}
        for r in rows[-24:]
    ]
