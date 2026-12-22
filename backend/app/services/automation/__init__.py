"""Automation engine package — event-driven + scheduled financial automation."""
from app.services.automation.engine import (
    run_rule, run_rules_for_user, run_event, simulate_rule, EVENT_TYPES,
)
from app.services.automation.context import build_context
from app.services.automation.conditions import condition_catalog, CONDITIONS
from app.services.automation.actions import action_catalog, COMPATIBLE_ACTIONS
from app.services.automation.subscriptions import (
    sync_subscription_reviews, list_subscriptions, alert_upcoming_payments,
)
from app.services.automation.reports_auto import generate_period_report, list_reports
from app.services.automation.scheduler import scheduler, evaluate_user

__all__ = [
    "run_rule", "run_rules_for_user", "run_event", "simulate_rule", "EVENT_TYPES",
    "build_context", "condition_catalog", "CONDITIONS",
    "action_catalog", "COMPATIBLE_ACTIONS",
    "sync_subscription_reviews", "list_subscriptions", "alert_upcoming_payments",
    "generate_period_report", "list_reports",
    "scheduler", "evaluate_user",
]
