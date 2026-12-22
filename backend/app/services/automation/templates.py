"""Ready-to-use automation rule templates.

Each template materialises a REAL database-backed AutomationRule through the
same validation path the rule builder uses — nothing here is a fake sample."""
from typing import Any, Dict, List

TEMPLATES: List[Dict[str, Any]] = [
    {
        "code": "spending_limit_guard",
        "name": "Spending Limit Guard",
        "description": "Weekly check: alert me when tracked monthly spending crosses ₹20,000.",
        "config": {
            "trigger_type": "scheduled", "schedule": "weekly",
            "condition_type": "monthly_spending_over", "threshold": 20000.0,
            "action_type": "generate_alert",
        },
    },
    {
        "code": "savings_rate_protector",
        "name": "Savings Rate Protector",
        "description": "Whenever my profile changes: recommend a safe saving level if the savings rate drops below 20%.",
        "config": {
            "trigger_type": "event", "event_type": "profile_updated",
            "condition_type": "savings_rate_below", "threshold": 20.0,
            "action_type": "generate_recommendation",
        },
    },
    {
        "code": "emi_risk_monitor",
        "name": "EMI Risk Monitor",
        "description": "Monthly check: alert me when EMI commitments exceed 30% of income.",
        "config": {
            "trigger_type": "scheduled", "schedule": "monthly",
            "condition_type": "emi_burden_over", "threshold": 30.0,
            "action_type": "generate_alert",
        },
    },
    {
        "code": "emergency_fund_guardian",
        "name": "Emergency Fund Guardian",
        "description": "Weekly check: recommend fund-building action when coverage falls below 3 months.",
        "config": {
            "trigger_type": "scheduled", "schedule": "weekly",
            "condition_type": "emergency_coverage_below", "threshold": 3.0,
            "action_type": "generate_recommendation",
        },
    },
    {
        "code": "goal_progress_monitor",
        "name": "Savings Goal Progress Monitor",
        "description": "Whenever a goal changes: recalculate the affordable contribution when a goal is behind schedule.",
        "config": {
            "trigger_type": "event", "event_type": "goal_updated",
            "condition_type": "goal_behind_schedule", "threshold": None,
            "action_type": "recalculate_goal_contribution",
        },
    },
    {
        "code": "cashflow_shortage_warning",
        "name": "Cash Flow Shortage Warning",
        "description": "After every transaction import: warn when the forecast month-end balance falls below ₹10,000.",
        "config": {
            "trigger_type": "event", "event_type": "transaction_imported",
            "condition_type": "predicted_balance_below", "threshold": 10000.0,
            "action_type": "warn_cash_shortage",
        },
    },
]


def template_catalog() -> List[Dict[str, Any]]:
    return [
        {"code": t["code"], "name": t["name"], "description": t["description"], "config": t["config"]}
        for t in TEMPLATES
    ]


def template_by_code(code: str) -> Dict[str, Any]:
    for t in TEMPLATES:
        if t["code"] == code:
            return t
    raise KeyError(code)
