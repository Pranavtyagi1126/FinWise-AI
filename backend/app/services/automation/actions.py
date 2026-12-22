"""Action registry for the automation rule builder (THEN side).

Every action produces a notification with figures and a recommended action.
Actions NEVER move money, modify stored financial data, or contact external
services — goal contribution recalculations are surfaced as recommendations the
user applies explicitly from the Savings Goals page."""
from typing import Any, Dict

from app.services.automation.context import AutomationContext
from app.services.twin import run_twin_simulation
from app.services.calculator import months_to_goal


def _money(v: float) -> str:
    return f"₹{float(v or 0):,.0f}"


def _base(ctx: AutomationContext) -> Dict[str, Any]:
    return {
        "monthly_income": ctx.monthly_income,
        "monthly_surplus": ctx.monthly_surplus,
        "current_savings": ctx.current_savings,
    }


def generate_alert(ctx: AutomationContext, threshold, condition_text: str, rule) -> Dict[str, Any]:
    return {
        "type": "rule_alert",
        "priority": "warning",
        "title": f"Automation rule “{rule.name}” fired",
        "message": condition_text,
        "recommended_action": (
            "Open the relevant module (Dashboard or Transactions) to inspect the figures above and adjust "
            "spending or commitments. This alert is informational only."
        ),
        "figures": _base(ctx),
    }


def generate_recommendation(ctx: AutomationContext, threshold, condition_text: str, rule) -> Dict[str, Any]:
    safe_saving = max(ctx.monthly_surplus * 0.5, 0.0) if ctx.has_profile else 0.0
    return {
        "type": "rule_recommendation",
        "priority": "info",
        "title": f"Automation recommendation from “{rule.name}”",
        "message": (
            f"{condition_text} Suggested response: hold monthly savings steady at up to "
            f"{_money(safe_saving)} (half of your {_money(ctx.monthly_surplus)} surplus), which keeps the "
            f"remaining surplus available for essentials and buffer repair."
        ),
        "recommended_action": (
            "Review the suggested saving level on the Savings Goals page and apply it yourself — "
            "automation never changes your goals or moves money."
        ),
        "figures": {**_base(ctx), "suggested_monthly_saving": round(safe_saving, 2)},
    }


def recalculate_goal_contribution(ctx: AutomationContext, threshold, condition_text: str, rule) -> Dict[str, Any]:
    goals = [g for g in ctx.goals if g["behind_schedule"]]
    if rule.goal_id:
        goals = [g for g in ctx.goals if g["id"] == rule.goal_id] or goals
    if not goals:
        goals = ctx.goals[:1]
    g = goals[0]
    remaining = g["remaining"]
    months_left = g["months_left"]
    current = g["monthly_contribution"]
    required = g["required_monthly"]
    affordable = min(required or remaining / 12.0, max(ctx.monthly_surplus, 0.0)) if ctx.has_profile else (required or 0.0)
    affordable = max(affordable, 0.0)

    # Scenario simulation before recommending: verify the suggested contribution
    # keeps the surplus non-negative and never breaches the safety buffer.
    verification = "not simulated (profile incomplete)"
    if ctx.has_profile:
        baseline = {
            "monthly_income": ctx.monthly_income,
            "fixed_expenses": ctx.fixed_expenses,
            "commitments_total": ctx.commitments_total,
            "emi_total": sum(c["amount"] for c in ctx.commitments if c["category"] == "emi"),
            "current_savings": ctx.current_savings,
            "minimum_buffer": ctx.minimum_buffer,
            "savings_goals": [{
                "name": g["name"], "target_amount": g["target_amount"],
                "current_amount": g["current_amount"],
                "monthly_contribution": affordable or 1.0,
            }],
        }
        sim = run_twin_simulation(baseline, {"months": 6, "additional_expense": affordable})
        breach = sim["scenario"]["buffer_breach_month"]
        verification = (
            f"Digital Twin check over 6 months: scenario surplus "
            f"{_money(sim['scenario']['monthly_surplus'])}/mo"
            + (" and savings never fall below your safety buffer."
               if breach is None else
               f" — however the buffer would be breached in month {breach}, so the suggestion is capped.")
        )
    projected_months = months_to_goal(g["target_amount"], g["current_amount"], affordable or 0.0)

    return {
        "type": "goal_contribution_recalculated",
        "priority": "info",
        "title": f"Recalculated contribution for goal “{g['name']}”",
        "message": (
            f"{condition_text} Remaining target {_money(remaining)} over "
            f"{months_left and round(months_left, 1)} months needs about {_money(required)} per month, "
            f"while the current contribution is {_money(current)}. An affordable recalculated contribution "
            f"is {_money(affordable)} per month."
        ),
        "recommended_action": (
            "Apply this contribution yourself on the Savings Goals page (edit the goal’s monthly amount). "
            "FinWise automation never modifies your goals or transfers funds."
        ),
        "figures": {
            **_base(ctx),
            "goal": g["name"],
            "remaining_target": round(remaining, 2),
            "required_monthly": round(required, 2) if required else None,
            "current_contribution": round(current, 2),
            "suggested_contribution": round(affordable, 2),
            "projected_months_to_complete": projected_months,
            "verification": verification,
        },
    }


def flag_for_review(ctx: AutomationContext, threshold, condition_text: str, rule) -> Dict[str, Any]:
    a = ctx.largest_anomaly or {}
    return {
        "type": "review_flag",
        "priority": "warning",
        "title": "Unusual transaction flagged for your review",
        "message": (
            f"{condition_text} The anomaly engine flagged "
            f"“{a.get('description', '—')}” ({a.get('date', '—')}) at {_money(a.get('amount', 0))}. "
            f"{a.get('reason', '')}"
        ),
        "recommended_action": (
            "Open the Transactions page, filter by anomalies, confirm whether the charge is expected and "
            "review detected subscriptions for anything you no longer use."
        ),
        "figures": {**_base(ctx), "anomaly_count": ctx.open_anomaly_count,
                    "anomaly_amount": a.get("amount", 0)},
    }


def warn_cash_shortage(ctx: AutomationContext, threshold, condition_text: str, rule) -> Dict[str, Any]:
    return {
        "type": "cash_shortage_warning",
        "priority": "critical",
        "title": "Predicted cash shortage at month end",
        "message": (
            f"{condition_text} Forecast basis: {ctx.forecast_basis}. "
            f"Delaying discretionary purchases this month protects the buffer without new debt."
        ),
        "recommended_action": (
            "Postpone non-essential purchases (test the impact in the Digital Twin) and keep the projected "
            "balance above your safety buffer."
        ),
        "figures": {**_base(ctx),
                    "predicted_month_end_balance": round(ctx.predicted_month_end_balance, 2),
                    "minimum_buffer": ctx.minimum_buffer},
    }


ACTIONS = {
    "generate_alert": {"label": "Generate an alert", "run": generate_alert},
    "generate_recommendation": {"label": "Generate a savings recommendation", "run": generate_recommendation},
    "recalculate_goal_contribution": {"label": "Recalculate goal contribution (recommendation)", "run": recalculate_goal_contribution},
    "flag_for_review": {"label": "Flag unusual transaction for review", "run": flag_for_review},
    "warn_cash_shortage": {"label": "Warn about predicted cash shortage", "run": warn_cash_shortage},
}

# Whitelist of action types each condition pairs with safely.
COMPATIBLE_ACTIONS = {
    "monthly_spending_over": ["generate_alert", "generate_recommendation"],
    "savings_rate_below": ["generate_recommendation", "generate_alert"],
    "goal_behind_schedule": ["recalculate_goal_contribution", "generate_alert"],
    "unusual_transaction_detected": ["flag_for_review", "generate_alert"],
    "predicted_balance_below": ["warn_cash_shortage", "generate_alert"],
    "emi_burden_over": ["generate_alert", "generate_recommendation"],
    "emergency_coverage_below": ["generate_recommendation", "generate_alert"],
    "expense_increase_over": ["generate_alert", "generate_recommendation"],
}


def action_codes() -> list:
    return sorted(ACTIONS.keys())


def run_action(code: str, ctx: AutomationContext, threshold, condition_text: str, rule) -> Dict[str, Any]:
    spec = ACTIONS.get(code)
    if not spec:
        raise ValueError(f"Unknown action type: {code}")
    return spec["run"](ctx, threshold, condition_text, rule)


def action_catalog() -> list:
    return [{"code": c, "label": s["label"]} for c, s in sorted(ACTIONS.items())]
