"""Automation context — a single snapshot of a user's financial state.

Built exclusively from the user's stored data by reusing the existing engines
(surplus math, health/risk scoring, forecasting, transaction analytics). Rule
conditions never see invented numbers."""
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, Any, List

from sqlalchemy.orm import Session

from app.models.financial import Transaction
from app.services.calculator import calculate_base_surplus
from app.services.forecasting import build_analytics


@dataclass
class AutomationContext:
    user_id: int
    has_profile: bool = False
    monthly_income: float = 0.0
    fixed_expenses: float = 0.0
    commitments_total: float = 0.0
    monthly_surplus: float = 0.0
    current_savings: float = 0.0
    minimum_buffer: float = 0.0
    savings_rate_pct: float = 0.0
    emi_burden_pct: float = 0.0
    emergency_coverage_months: float = 0.0
    tracked_month_spending: float = 0.0
    previous_month_spending: float = 0.0
    expense_increase_pct: float = 0.0
    predicted_month_end_balance: float = 0.0
    forecast_basis: str = ""
    open_anomaly_count: int = 0
    largest_anomaly: Dict[str, Any] = field(default_factory=dict)
    goals: List[Dict[str, Any]] = field(default_factory=list)
    commitments: List[Dict[str, Any]] = field(default_factory=list)
    forecast_methodology: str = ""


def build_context(db: Session, user) -> AutomationContext:
    profile = user.financial_profile
    ctx = AutomationContext(user_id=user.id)

    txns = db.query(Transaction).filter(Transaction.user_id == user.id).all()
    ctx.commitments = [
        {"id": c.id, "name": c.name, "amount": c.amount, "category": c.category}
        for c in user.commitments
    ]
    commitments_total = sum(c["amount"] for c in ctx.commitments)

    anomalies = [t for t in txns if t.is_anomaly and t.txn_type == "expense"]
    ctx.open_anomaly_count = len(anomalies)
    if anomalies:
        biggest = max(anomalies, key=lambda t: t.amount)
        ctx.largest_anomaly = {
            "description": biggest.description,
            "amount": float(biggest.amount),
            "reason": biggest.anomaly_reason or "",
            "date": biggest.txn_date.isoformat(),
        }

    # Tracked monthly spending — current and previous calendar month
    now = date.today()
    this_key = now.strftime("%Y-%m")
    prev = now.replace(day=1)
    prev_key = (prev - timedelta(days=1)).strftime("%Y-%m")
    ctx.tracked_month_spending = sum(
        float(t.amount) for t in txns
        if t.txn_type == "expense" and t.txn_date.strftime("%Y-%m") == this_key
    )
    ctx.previous_month_spending = sum(
        float(t.amount) for t in txns
        if t.txn_type == "expense" and t.txn_date.strftime("%Y-%m") == prev_key
    )
    if ctx.previous_month_spending > 0:
        ctx.expense_increase_pct = (
            (ctx.tracked_month_spending - ctx.previous_month_spending)
            / ctx.previous_month_spending * 100.0
        )

    # Goals: pace + required monthly funding (reuse goal math shapes)
    now_date = date.today()
    for g in user.savings_goals:
        if not g.is_active:
            continue
        remaining = max(float(g.target_amount) - float(g.current_amount or 0), 0.0)
        months_left = ((g.target_date - now_date).days / 30.0) if g.target_date else None
        required = (remaining / months_left) if (months_left and months_left > 0 and remaining > 0) else None
        ctx.goals.append({
            "id": g.id,
            "name": g.name,
            "target_amount": float(g.target_amount),
            "current_amount": float(g.current_amount or 0),
            "monthly_contribution": float(g.monthly_contribution or 0),
            "target_date": g.target_date.isoformat() if g.target_date else None,
            "remaining": remaining,
            "months_left": months_left,
            "required_monthly": required,
            "behind_schedule": bool(
                required is not None
                and remaining > 0
                and float(g.monthly_contribution or 0) < required * 0.999
            ),
        })

    if not profile:
        return ctx

    ctx.has_profile = True
    ctx.monthly_income = float(profile.monthly_income)
    ctx.fixed_expenses = float(profile.fixed_expenses)
    ctx.commitments_total = float(commitments_total)
    ctx.current_savings = float(profile.current_savings)
    ctx.minimum_buffer = float(profile.minimum_buffer)
    ctx.monthly_surplus = float(calculate_base_surplus(
        profile.monthly_income, profile.fixed_expenses, commitments_total))
    if ctx.monthly_income > 0:
        ctx.savings_rate_pct = round(ctx.monthly_surplus / ctx.monthly_income * 100.0, 2)
    emi_total = sum(c["amount"] for c in ctx.commitments if c["category"] == "emi")
    if ctx.monthly_income > 0:
        ctx.emi_burden_pct = round(emi_total / ctx.monthly_income * 100.0, 2)
    essentials = ctx.fixed_expenses + ctx.commitments_total
    ctx.emergency_coverage_months = (
        round(ctx.current_savings / essentials, 2) if essentials > 0 else 0.0
    )

    # Predicted month-end balance from the existing forecasting engine
    analytics = build_analytics(
        txns, profile.monthly_income, profile.fixed_expenses, commitments_total,
        profile.current_savings,
        [{"name": g["name"], "target_amount": g["target_amount"],
          "current_amount": g["current_amount"],
          "monthly_contribution": g["monthly_contribution"]} for g in ctx.goals],
        horizon=1,
    )
    month1 = (analytics.get("cashflow_forecast") or [{}])[0]
    ctx.predicted_month_end_balance = float(month1.get("projected_savings", ctx.current_savings))
    ctx.forecast_basis = analytics.get("forecast_basis", "")
    ctx.forecast_methodology = analytics.get("methodology", "")
    return ctx
