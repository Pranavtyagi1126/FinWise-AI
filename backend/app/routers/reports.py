"""Reports endpoints — structured report payloads and CSV export."""
import csv
import io
import json
from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import Optional

from app.database.database import get_db
from app.models.user import User
from app.models.financial import Transaction, DecisionLog
from app.routers.deps import get_current_user
from app.services.health import health_score_from_user
from app.services.risk import build_risk_assessment
from app.services.recommendations import generate_recommendations
from app.services.forecasting import build_analytics, monthly_aggregates
from app.services.calculator import calculate_base_surplus

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


def _bundle(db: Session, user: User, month: Optional[str]) -> dict:
    profile = user.financial_profile
    commitments_total = sum(c.amount for c in user.commitments)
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
    txns = db.query(Transaction).filter(Transaction.user_id == user.id).order_by(Transaction.txn_date).all()
    if month:
        txns = [t for t in txns if t.txn_date.strftime("%Y-%m") == month]
    monthly = monthly_aggregates(txns)
    cat_totals = {}
    for t in txns:
        if t.txn_type == "expense":
            cat_totals[t.category] = cat_totals.get(t.category, 0.0) + float(t.amount)
    analytics = build_analytics(
        txns,
        profile.monthly_income if profile else 0,
        profile.fixed_expenses if profile else 0,
        commitments_total,
        profile.current_savings if profile else 0,
        [{"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount,
          "monthly_contribution": g.monthly_contribution} for g in user.savings_goals if g.is_active],
    ) if profile else {}
    decisions = (
        db.query(DecisionLog)
        .filter(DecisionLog.user_id == user.id)
        .order_by(DecisionLog.created_at.desc())
        .limit(10)
        .all()
    )
    recommendations = generate_recommendations(
        profile.monthly_income, profile.fixed_expenses, commitments_total,
        profile.current_savings,
        [{"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount,
          "monthly_contribution": g.monthly_contribution} for g in user.savings_goals if g.is_active],
        cat_totals,
        risk.get("priority_order", []),
    ) if profile else []
    surplus = calculate_base_surplus(
        profile.monthly_income, profile.fixed_expenses, commitments_total
    ) if profile else 0.0
    return {
        "generated_at": date.today().isoformat(),
        "month": month,
        "profile": {
            "monthly_income": profile.monthly_income if profile else 0,
            "fixed_expenses": profile.fixed_expenses if profile else 0,
            "commitments_total": commitments_total,
            "current_savings": profile.current_savings if profile else 0,
            "monthly_surplus": surplus,
        } if profile else None,
        "health": health,
        "risk": risk,
        "spending": {
            "monthly": monthly,
            "categories": dict(sorted(cat_totals.items(), key=lambda kv: -kv[1])),
            "transaction_count": len(txns),
        },
        "analytics": {
            "cashflow_forecast": analytics.get("cashflow_forecast", []),
            "methodology": analytics.get("methodology", ""),
            "data_sufficiency": analytics.get("data_sufficiency", {}),
        },
        "goals": [
            {"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount,
             "progress_pct": round(min(100.0, (g.current_amount / g.target_amount * 100) if g.target_amount else 0), 1)}
            for g in user.savings_goals if g.is_active
        ],
        "purchase_simulations": [
            {"item_name": d.item_name, "purchase_amount": d.purchase_amount,
             "purchase_type": d.purchase_type, "final_decision": d.final_decision,
             "created_at": d.created_at.isoformat() if d.created_at else None}
            for d in decisions
        ],
        "recommendations": recommendations,
        "disclaimer": ("Educational analysis generated from your stored data. Not professional financial advice."),
    }


@router.get("/overview")
def report_overview(
    month: Optional[str] = Query(None, description="YYYY-MM; omit for all history"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _bundle(db, current_user, month)


@router.get("/export/csv")
def export_csv(
    kind: str = Query("summary", pattern="^(summary|transactions)$"),
    month: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    def send(filename: str, header, rows):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(header)
        for r in rows:
            w.writerow(r)
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    if kind == "transactions":
        q = db.query(Transaction).filter(Transaction.user_id == current_user.id)
        rows = q.order_by(Transaction.txn_date).all()
        return send(
            "finwise_transactions.csv",
            ["date", "description", "amount", "type", "category", "source", "recurring", "anomaly"],
            [[t.txn_date.isoformat(), t.description, t.amount, t.txn_type, t.category, t.source,
              "yes" if t.is_recurring else "no", "yes" if t.is_anomaly else "no"] for t in rows],
        )

    data = _bundle(db, current_user, month)
    rows = []
    p = data.get("profile") or {}
    rows.append(["Generated", data["generated_at"]])
    rows.append(["Monthly income", p.get("monthly_income", "")])
    rows.append(["Fixed expenses", p.get("fixed_expenses", "")])
    rows.append(["Commitments total", p.get("commitments_total", "")])
    rows.append(["Current savings", p.get("current_savings", "")])
    rows.append(["Monthly surplus", p.get("monthly_surplus", "")])
    rows.append(["Health score", data["health"].get("score", "")])
    rows.append(["Health classification", data["health"].get("classification", "")])
    rows.append(["Risk classification", data["risk"].get("classification", "")])
    rows.append(["Risk indicators detected", data["risk"].get("indicator_count", "")])
    rows.append([])
    rows.append(["CATEGORY", "TOTAL"])
    for cat, total in data["spending"]["categories"].items():
        rows.append([cat, total])
    rows.append([])
    rows.append(["RECOMMENDATION", "PRIORITY", "IMPACT"])
    for r in data["recommendations"]:
        rows.append([r["title"], r["priority"], r["estimated_impact"]])
    return send("finwise_summary.csv", ["Section", "Value"], rows)
