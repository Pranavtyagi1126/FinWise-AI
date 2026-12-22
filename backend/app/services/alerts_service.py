"""
FinWise AI — Automation & Smart Alerts engine.

Alerts are generated on demand (explicit refresh or dashboard load) and stored
as in-app notifications. There is NO background scheduler: every alert states
when it was evaluated. Deduplication uses stable event keys per calendar day.
"""
from datetime import date, timedelta
from typing import Dict, Any, List
import json

from sqlalchemy.orm import Session
from app.models.financial import Notification, Transaction, SavingsGoal
from app.services.calculator import calculate_base_surplus
from app.services.transactions_service import detect_recurring, detect_anomalies


def _push(db: Session, user_id: int, key: str, type_: str, title: str, message: str, priority: str,
          recommended_action: str = "", figures: Dict[str, Any] | None = None):
    today_key = f"{key}:{date.today().isoformat()}"
    exists = db.query(Notification).filter(
        Notification.user_id == user_id, Notification.event_key == today_key
    ).first()
    if exists:
        return
    db.add(Notification(
        user_id=user_id, event_key=today_key, type=type_,
        title=title, message=message, priority=priority,
        recommended_action=recommended_action or None,
        figures_json=json.dumps(figures, default=str) if figures else None,
    ))


def refresh_alerts(db: Session, user) -> int:
    """Recompute all alert rules for the user; returns number of new alerts."""
    if not user.financial_profile:
        return 0
    profile = user.financial_profile
    commitments_total = sum(c.amount for c in user.commitments)
    surplus = calculate_base_surplus(profile.monthly_income, profile.fixed_expenses, commitments_total)
    created_before = db.query(Notification).filter(Notification.user_id == user.id).count()

    now = date.today()
    month_start = now.replace(day=1)

    # Keep derived transaction flags current before alerting on them.
    detect_recurring(db, user.id)
    detect_anomalies(db, user.id)

    txns = db.query(Transaction).filter(Transaction.user_id == user.id).all()

    # 1 — Upcoming recurring payments (commitments renew next month)
    for c in user.commitments:
        _push(db, user.id, f"commitment:{c.id}", "upcoming_payment",
              f"Upcoming payment: {c.name}",
              f"Your recurring commitment “{c.name}” of ₹{c.amount:,.0f} ({c.category}) renews next month. "
              f"Keep ₹{c.amount:,.0f} available.",
              "info")

    # 2 — Recurring expenses detected from transactions not yet tracked as commitments
    recurring_txns = [t for t in txns if t.is_recurring and t.txn_type == "expense"]
    known_names = {(c.name or "").lower() for c in user.commitments}
    untracked = {}
    for t in recurring_txns:
        key = (t.recurring_key or t.description.lower())
        untracked.setdefault(key, []).append(float(t.amount))
    for key, amounts in list(untracked.items())[:5]:
        sample_desc = next((t.description for t in recurring_txns if (t.recurring_key or t.description.lower()) == key), "")
        if sample_desc.lower() in known_names:
            continue
        avg = sum(amounts) / len(amounts)
        _push(db, user.id, f"recurring_untracked:{key[:30]}", "recurring_detected",
              f"Recurring expense detected: {sample_desc.title()}",
              f"This merchant charged you in multiple months (average ₹{avg:,.0f}) but it is not in your "
              f"tracked commitments. Add it to your profile so projections stay accurate.",
              "info")

    # 3 — Unusual transactions this month
    anomalies = [t for t in txns if t.is_anomaly and t.txn_date >= month_start - timedelta(days=30)]
    if anomalies:
        biggest = max(anomalies, key=lambda t: t.amount)
        _push(db, user.id, "anomalies:recent", "unusual_spending",
              f"{len(anomalies)} unusual transaction(s) detected",
              f"Largest: “{biggest.description}” for ₹{biggest.amount:,.0f}. {biggest.anomaly_reason or ''} "
              f"Review these entries on the Transactions page.",
              "warning",
              recommended_action="Open Transactions → filter Anomalies and confirm whether each flagged charge was expected.",
              figures={"count": len(anomalies), "largest_amount": float(biggest.amount),
                       "largest_description": biggest.description})

    # 4 — Monthly spending summary when last month has data
    last_month_end = month_start - timedelta(days=1)
    last_month_key = last_month_end.strftime("%Y-%m")
    last_month_exp = sum(t.amount for t in txns
                         if t.txn_type == "expense" and t.txn_date.strftime("%Y-%m") == last_month_key)
    last_month_inc = sum(t.amount for t in txns
                         if t.txn_type == "income" and t.txn_date.strftime("%Y-%m") == last_month_key)
    if last_month_exp > 0:
        _push(db, user.id, "monthly_summary", "monthly_summary",
              f"Monthly summary ready for {last_month_key}",
              f"Recorded income ₹{last_month_inc:,.0f} and expenses ₹{last_month_exp:,.0f} (net "
              f"₹{last_month_inc - last_month_exp:,.0f}). Full breakdown available in Reports.",
              "info")

    # 5 — Budget threshold: current-month tracked spending vs profile budget
    this_month_exp = sum(t.amount for t in txns
                         if t.txn_type == "expense" and t.txn_date >= month_start)
    budget = profile.fixed_expenses + commitments_total
    if budget > 0 and this_month_exp > budget * 0.9:
        _push(db, user.id, "budget_threshold", "budget_threshold",
              "Spending approaching your monthly budget",
              f"Tracked expenses this month are ₹{this_month_exp:,.0f} against a budget of "
              f"₹{budget:,.0f} ({this_month_exp / budget * 100:.0f}% used).",
              "warning",
              recommended_action="Pause discretionary purchases for the rest of the month or raise the budget consciously in Settings.",
              figures={"month_spending": round(this_month_exp, 2), "budget": round(budget, 2)})

    # 6 — Savings goal alerts (unfunded or behind pace)
    for g in user.savings_goals:
        if g.is_active and (g.monthly_contribution or 0) <= 0 and g.target_amount > (g.current_amount or 0):
            _push(db, user.id, f"goal_unfunded:{g.id}", "goal_alert",
                  f"Goal “{g.name}” has no monthly contribution",
                  "Without a contribution this goal has no completion timeline. Set one on the Savings Goals page.",
                  "warning")
        if g.target_date and g.is_active:
            months_left = max((g.target_date - now).days // 30, 1)
            remaining = max(g.target_amount - (g.current_amount or 0), 0)
            required = remaining / months_left
            if required > max(surplus, 0) and remaining > 0:
                _push(db, user.id, f"goal_behind:{g.id}", "goal_alert",
                      f"Goal “{g.name}” is behind schedule",
                      f"Reaching it by {g.target_date.isoformat()} needs ₹{required:,.0f}/mo but your surplus "
                      f"is ₹{max(surplus, 0):,.0f}/mo. Extend the date or raise contributions.",
                      "warning",
                      recommended_action="Open Savings Goals, lower the monthly contribution to an affordable level or extend the target date.",
                      figures={"goal": g.name, "required_monthly": round(required, 2),
                               "surplus": round(max(surplus, 0), 2)})

    # 7 — Cash-flow risk
    essentials_total = profile.fixed_expenses + commitments_total
    if surplus < 0:
        _push(db, user.id, "negative_surplus", "health_change",
              "Financial health warning: negative monthly surplus",
              f"Your essentials exceed income by ₹{-surplus:,.0f} per month. This is the single highest "
              f"priority risk detected.",
              "critical",
              recommended_action="Cut one recurring commitment or fixed expense this week to return the surplus to positive.",
              figures={"monthly_surplus": round(surplus, 2), "essentials": round(essentials_total, 2),
                       "income": round(profile.monthly_income, 2)})
    elif profile.current_savings < profile.minimum_buffer:
        _push(db, user.id, "buffer_low", "health_change",
              "Savings below your minimum safety buffer",
              f"Savings of ₹{profile.current_savings:,.0f} are under your ₹{profile.minimum_buffer:,.0f} buffer.",
              "critical")

    db.commit()
    after = db.query(Notification).filter(Notification.user_id == user.id).count()
    return after - created_before
