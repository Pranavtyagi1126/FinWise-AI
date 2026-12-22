"""Core automation engine: evaluate rules, execute actions, persist history.

Idempotency is enforced twice:
  1. Query-time: an existing success/skipped execution with the same dedupe
     key short-circuits the run.
  2. Database-time: a UNIQUE partial index on dedupe_key (excluding 'failed'
     rows) makes concurrent duplicate commits impossible; an IntegrityError is
     rolled back and resolved to the existing execution.

Failed executions are exempt from uniqueness so they can be retried safely."""
import json
import logging
from datetime import datetime, date
from typing import Optional, Dict, Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.financial import AutomationRule, AutomationExecution, Notification
from app.services.automation.context import build_context, AutomationContext
from app.services.automation.conditions import (
    evaluate_condition, describe_condition, observe_condition, CONDITIONS,
)
from app.services.automation.actions import run_action, ACTIONS, COMPATIBLE_ACTIONS

logger = logging.getLogger("finwise.automation")

TRIGGER_EVENT = "event"
TRIGGER_SCHEDULED = "scheduled"
TRIGGER_MANUAL = "manual"

EVENT_TYPES = ("transaction_imported", "transactions_cleared", "profile_updated", "goal_updated")


def _now() -> datetime:
    return datetime.utcnow()


def _dedupe_key(rule, triggered_by: str, event_key: Optional[str]) -> str:
    identity = event_key if triggered_by == TRIGGER_EVENT and event_key else date.today().isoformat()
    return f"rule:{rule.id}:{triggered_by}:{identity}"


def _existing_success(db: Session, rule_id: int, dedupe: str) -> Optional[AutomationExecution]:
    return (
        db.query(AutomationExecution)
        .filter(AutomationExecution.rule_id == rule_id,
                AutomationExecution.dedupe_key == dedupe,
                AutomationExecution.status.in_(("success", "skipped")))
        .first()
    )


def _commit_or_resolve_duplicate(db: Session, rule_id: int, dedupe: str, execution) -> AutomationExecution:
    """Commit; if a concurrent worker inserted the same dedupe key first,
    roll back and return their execution instead of raising."""
    try:
        db.commit()
        return execution
    except IntegrityError:
        db.rollback()
        existing = _existing_success(db, rule_id, dedupe)
        if existing:
            return existing
        raise


def _write_notification(db: Session, user_id: int, rule, payload: dict, dedupe_key: str) -> Notification:
    """Persist the action's notification exactly once (unique user+event key)."""
    existing = db.query(Notification).filter(
        Notification.user_id == user_id, Notification.event_key == dedupe_key
    ).first()
    if existing:
        return existing
    return Notification(
        user_id=user_id,
        event_key=dedupe_key,
        type=payload.get("type", "rule_alert"),
        title=payload.get("title", "Automation alert")[:200],
        message=payload.get("message", ""),
        priority=payload.get("priority", "info"),
        recommended_action=payload.get("recommended_action"),
        figures_json=json.dumps(payload.get("figures", {}), default=str),
    )


def simulate_rule(db: Session, user, condition_type: str, threshold, action_type: str,
                  goal_id: Optional[int] = None) -> Dict[str, Any]:
    """Evaluate a rule configuration against current data WITHOUT executing it.

    Performs no writes: no execution rows, no notifications, no data changes."""
    spec = CONDITIONS.get(condition_type) or {}
    ctx: AutomationContext = build_context(db, user)
    observed = observe_condition(condition_type, ctx)
    profile_dependent = condition_type in (
        "savings_rate_below", "emi_burden_over", "emergency_coverage_below",
        "predicted_balance_below", "monthly_spending_over",
    )
    evaluable = bool(ctx.has_profile) if profile_dependent else True
    passed = False
    reason = ""
    if not evaluable:
        reason = "Financial profile is not set up, so this condition cannot be evaluated yet."
    else:
        import types
        shim = types.SimpleNamespace(goal_id=goal_id)
        try:
            passed = bool(evaluate_condition(condition_type, ctx, threshold, shim))
        except Exception as exc:
            reason = f"Condition evaluation failed during simulation: {exc}"
    action_label = (ACTIONS.get(action_type) or {}).get("label", action_type)
    return {
        "condition_type": condition_type,
        "condition_label": spec.get("label", condition_type),
        "comparison": spec.get("comparison", ""),
        "observed_value": observed,
        "threshold": threshold,
        "condition_passed": passed,
        "would_execute": passed,
        "reason": reason,
        "action_type": action_type,
        "action_label": action_label,
        "action_explanation": (
            f"If triggered, this rule would {action_label[0].lower() + action_label[1:]} — "
            "creating an in-app alert/recommendation only; simulation performs no writes at all."
        ),
        "note": "Dry-run only: no alerts, executions or financial records were created.",
    }


def run_rule(db: Session, user, rule: AutomationRule, triggered_by: str, event_key: Optional[str] = None) -> AutomationExecution:
    """Evaluate one rule and record the outcome. Never raises: failures are stored."""
    dedupe = _dedupe_key(rule, triggered_by, event_key)

    existing = _existing_success(db, rule.id, dedupe)
    if existing:
        return existing

    execution = AutomationExecution(
        user_id=user.id, rule_id=rule.id, triggered_by=triggered_by, dedupe_key=dedupe,
    )
    db.add(execution)
    rule.last_run_at = _now()

    details: Dict[str, Any] = {
        "trigger_source": triggered_by,
        "condition": rule.condition_type,
        "condition_label": (CONDITIONS.get(rule.condition_type) or {}).get("label", rule.condition_type),
        "observed_value": None,
        "threshold": rule.threshold,
        "condition_passed": None,
        "action_attempted": rule.action_type,
        "action_result": None,
        "executed_at": _now().isoformat(),
    }

    try:
        if rule.status != "active":
            execution.status = "skipped"
            execution.detail = f"Rule is {rule.status}; evaluation skipped."
            details["action_result"] = f"Skipped — rule is {rule.status}."
            details["note"] = execution.detail
            execution.details_json = json.dumps(details, default=str)
            return _commit_or_resolve_duplicate(db, rule.id, dedupe, execution)

        ctx: AutomationContext = build_context(db, user)
        details["observed_value"] = observe_condition(rule.condition_type, ctx)

        if rule.condition_type in (
            "savings_rate_below", "emi_burden_over", "emergency_coverage_below",
        ) and not ctx.has_profile:
            execution.status = "skipped"
            execution.detail = "Financial profile not set up; condition cannot be evaluated."
            details["condition_passed"] = False
            details["action_result"] = "Not executed — profile missing."
            details["note"] = execution.detail
            execution.details_json = json.dumps(details, default=str)
            return _commit_or_resolve_duplicate(db, rule.id, dedupe, execution)

        met = evaluate_condition(rule.condition_type, ctx, rule.threshold, rule)
        details["condition_passed"] = bool(met)
        if not met:
            execution.status = "skipped"
            execution.detail = "Condition evaluated as not met."
            details["action_result"] = "Not executed — condition not met."
            execution.details_json = json.dumps(details, default=str)
            return _commit_or_resolve_duplicate(db, rule.id, dedupe, execution)

        condition_text = describe_condition(rule.condition_type, ctx, rule.threshold)
        payload = run_action(rule.action_type, ctx, rule.threshold, condition_text, rule)
        notification = _write_notification(db, user.id, rule, payload, dedupe)
        db.add(notification)
        details["action_result"] = f"Notification created: “{notification.title}”."
        details["note"] = condition_text
        execution.status = "success"
        execution.detail = (
            f"Condition met — {condition_text} Action “{rule.action_type}” produced notification "
            f"“{notification.title}”."
        )
        execution.details_json = json.dumps(details, default=str)
        return _commit_or_resolve_duplicate(db, rule.id, dedupe, execution)

    except Exception as exc:  # record failure, keep the request path alive
        db.rollback()
        logger.exception("Automation rule %s failed: %s", rule.id, exc)
        failed = AutomationExecution(
            user_id=user.id, rule_id=rule.id, triggered_by=triggered_by,
            dedupe_key=f"{dedupe}:failed:{_now().isoformat()}",
            status="failed",
            detail="Condition evaluation or action execution raised an error.",
            details_json=json.dumps({**details, "action_result": "Failed — see error field."}, default=str),
            error=str(exc)[:1000],
        )
        db.add(failed)
        try:
            rule.last_run_at = _now()
            db.commit()
        except Exception:
            db.rollback()
        return failed


def run_rules_for_user(db: Session, user, triggered_by: str, event_type: Optional[str] = None,
                       event_key: Optional[str] = None) -> list:
    """Run every matching active-status rule of the user for a trigger."""
    rules = (
        db.query(AutomationRule)
        .filter(AutomationRule.user_id == user.id)
        .order_by(AutomationRule.id.asc())
        .all()
    )
    executed = []
    for rule in rules:
        if triggered_by == TRIGGER_EVENT and (rule.trigger_type != "event" or rule.event_type != event_type):
            continue
        if triggered_by == TRIGGER_SCHEDULED and rule.trigger_type != "scheduled":
            continue
        executed.append(run_rule(db, user, rule, triggered_by, event_key))
    return executed


def run_event(db: Session, user, event_type: str, event_key: Optional[str] = None) -> dict:
    """Event-driven entry point called after relevant financial data changes."""
    if event_type not in EVENT_TYPES:
        raise ValueError(f"Unsupported automation event: {event_type}")

    from app.services.automation.subscriptions import sync_subscription_reviews, alert_upcoming_payments
    sync_subscription_reviews(db, user)
    if event_type == "transaction_imported":
        alert_upcoming_payments(db, user, days_ahead=7)

    executions = run_rules_for_user(db, user, TRIGGER_EVENT, event_type=event_type, event_key=event_key)
    return {
        "event_type": event_type,
        "rules_evaluated": len(executions),
        "succeeded": sum(1 for e in executions if e.status == "success"),
        "skipped": sum(1 for e in executions if e.status == "skipped"),
        "failed": sum(1 for e in executions if e.status == "failed"),
    }


# Exported for routers/templates so configuration always flows through the same
# validation surfaces the rule builder uses.
def action_catalog_for_condition(condition_type: str) -> list:
    return COMPATIBLE_ACTIONS.get(condition_type, [])
