"""Automation engine API — rules, executions, subscriptions, reports, overview."""
import json
from datetime import datetime, date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any

from app.database.database import get_db
from app.models.user import User
from app.models.financial import (
    AutomationRule, AutomationExecution, SubscriptionReview, GeneratedReport,
    Notification, SavingsGoal,
)
from app.routers.deps import get_current_user
from app.core.audit import log_event
from app.services.automation import EVENT_TYPES
from app.schemas.automation import RuleCreate, RuleUpdate, SubscriptionReviewIn, GenerateReportIn
from app.services.automation import (
    run_rule, run_event, simulate_rule, list_subscriptions, sync_subscription_reviews,
    generate_period_report, list_reports, scheduler, evaluate_user,
    condition_catalog, action_catalog,
)
from app.services.automation.templates import template_catalog, template_by_code

router = APIRouter(prefix="/api/v1/automation", tags=["automation"])


def _rule_out(db: Session, rule: AutomationRule) -> dict:
    executions = (
        db.query(AutomationExecution)
        .filter(AutomationExecution.rule_id == rule.id)
        .order_by(AutomationExecution.created_at.desc())
        .all()
    )
    return {
        "id": rule.id,
        "name": rule.name,
        "description": rule.description,
        "trigger_type": rule.trigger_type,
        "event_type": rule.event_type,
        "schedule": rule.schedule,
        "condition_type": rule.condition_type,
        "threshold": rule.threshold,
        "goal_id": rule.goal_id,
        "action_type": rule.action_type,
        "status": rule.status,
        "last_run_at": rule.last_run_at,
        "created_at": rule.created_at,
        "execution_count": len(executions),
        "last_execution_status": executions[0].status if executions else None,
    }


def _get_rule(db: Session, user: User, rule_id: int) -> AutomationRule:
    rule = (
        db.query(AutomationRule)
        .filter(AutomationRule.id == rule_id, AutomationRule.user_id == user.id)
        .first()
    )
    if not rule:
        raise HTTPException(status_code=404, detail="Automation rule not found")
    return rule


def _validate_goal(db: Session, user: User, goal_id: Optional[int]):
    if goal_id is None:
        return None
    goal = db.query(SavingsGoal).filter(
        SavingsGoal.id == goal_id, SavingsGoal.user_id == user.id
    ).first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found for this user")
    return goal


# ── Overview & catalogs ───────────────────────────────────────────────────────

@router.get("/catalog")
def catalog():
    return {
        "conditions": condition_catalog(),
        "actions": action_catalog(),
        "events": ["transaction_imported", "transactions_cleared", "profile_updated", "goal_updated"],
        "schedules": ["weekly", "monthly"],
    }


# ── Rule templates ─────────────────────────────────────────────────────────────

@router.get("/templates")
def templates():
    return template_catalog()


@router.post("/templates/create")
def create_from_template(
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    code = payload.get("code")
    try:
        template = template_by_code(code)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown template code: {code}")

    existing = (
        db.query(AutomationRule)
        .filter(AutomationRule.user_id == current_user.id, AutomationRule.name == template["name"])
        .first()
    )
    if existing:
        return {"created": False, "rule_id": existing.id,
                "message": f"Rule “{template['name']}” already exists in your account."}

    config = template["config"]
    validated = RuleCreate.model_validate({
        "name": template["name"], "description": template["description"], **config,
    })
    rule = AutomationRule(
        user_id=current_user.id,
        name=validated.name,
        description=validated.description,
        trigger_type=validated.trigger_type,
        event_type=validated.event_type,
        schedule=validated.schedule,
        condition_type=validated.condition_type,
        threshold=validated.threshold,
        goal_id=validated.goal_id,
        action_type=validated.action_type,
        status="active",
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    log_event(db, "automation_rule_created", f"Template '{template['code']}' created rule '{rule.name}'",
              user_id=current_user.id)
    return {"created": True, "rule_id": rule.id, "message": f"Rule “{rule.name}” created from template.",
            "rule": _rule_out(db, rule)}


# ── Rule simulation (dry run) ──────────────────────────────────────────────────

@router.post("/rules/simulate")
def simulate(
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Test a rule against current data WITHOUT executing it (no writes at all)."""
    rule_id = payload.get("rule_id")
    condition_type = payload.get("condition_type")
    action_type = payload.get("action_type")
    threshold = payload.get("threshold")
    goal_id = payload.get("goal_id")

    if rule_id:
        rule = _get_rule(db, current_user, int(rule_id))
        condition_type = rule.condition_type
        action_type = rule.action_type
        threshold = rule.threshold
        goal_id = rule.goal_id
    elif not condition_type:
        raise HTTPException(status_code=422, detail="Provide rule_id or a full rule configuration.")

    if condition_type not in {c["code"] for c in condition_catalog()}:
        raise HTTPException(status_code=422, detail=f"Unknown condition type: {condition_type}")
    if action_type not in {a["code"] for a in action_catalog()}:
        raise HTTPException(status_code=422, detail=f"Unknown action type: {action_type}")

    result = simulate_rule(db, current_user, condition_type, threshold, action_type, goal_id)
    log_event(db, "automation_rule_simulated",
              f"Dry-run of condition '{condition_type}' (passed={result['condition_passed']})",
              user_id=current_user.id)
    return result


@router.get("/overview")
def overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rules = db.query(AutomationRule).filter(AutomationRule.user_id == current_user.id).all()
    since = datetime.utcnow() - timedelta(days=30)
    executions = (
        db.query(AutomationExecution)
        .filter(AutomationExecution.user_id == current_user.id,
                AutomationExecution.created_at >= since)
        .all()
    )
    all_executions = db.query(AutomationExecution).filter(
        AutomationExecution.user_id == current_user.id
    ).all()
    unresolved = db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_resolved.is_(False)
    ).count()
    subs = db.query(SubscriptionReview).filter(SubscriptionReview.user_id == current_user.id).all()
    horizon = date.today() + timedelta(days=7)
    due_soon = [s for s in subs if s.next_due and date.today() <= s.next_due <= horizon]
    reports = (
        db.query(GeneratedReport)
        .filter(GeneratedReport.user_id == current_user.id)
        .order_by(GeneratedReport.created_at.desc())
        .all()
    )
    latest_periods: Dict[str, Optional[str]] = {"weekly": None, "monthly": None}
    for r in reports:
        if latest_periods.get(r.period_type) is None:
            latest_periods[r.period_type] = r.period_key

    # Impact analytics — computed from real rows only.
    alerts_by_automation = db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.event_key.like("rule:%"),
    ).count()
    goal_warnings = db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.type.in_(("goal_alert", "goal_contribution_recalculated")),
    ).count()
    cashflow_warnings = db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.type.in_(("cash_shortage_warning", "budget_threshold")),
    ).count()
    success_counts: Dict[int, int] = {}
    for e in all_executions:
        if e.status == "success":
            success_counts[e.rule_id] = success_counts.get(e.rule_id, 0) + 1
    rule_name_by_id = {r.id: r.name for r in rules}
    top_rules = sorted(
        ({"rule_id": rid, "rule_name": rule_name_by_id.get(rid, f"rule #{rid}"),
          "successful_executions": count}
        for rid, count in success_counts.items()),
        key=lambda x: -x["successful_executions"],
    )[:5]
    recent_rows = (
        db.query(AutomationExecution)
        .filter(AutomationExecution.user_id == current_user.id)
        .order_by(AutomationExecution.created_at.desc())
        .limit(8)
        .all()
    )
    recent_activity = [
        {"rule_id": e.rule_id, "rule_name": rule_name_by_id.get(e.rule_id, f"rule #{e.rule_id}"),
         "status": e.status, "triggered_by": e.triggered_by,
         "created_at": e.created_at.isoformat() if e.created_at else None}
        for e in recent_rows
    ]

    return {
        "rules_total": len(rules),
        "rules_active": sum(1 for r in rules if r.status == "active"),
        "rules_paused": sum(1 for r in rules if r.status == "paused"),
        "rules_disabled": sum(1 for r in rules if r.status == "disabled"),
        "executions_30d": {
            "total": len(executions),
            "success": sum(1 for e in executions if e.status == "success"),
            "skipped": sum(1 for e in executions if e.status == "skipped"),
            "failed": sum(1 for e in executions if e.status == "failed"),
        },
        "executions_total": {
            "total": len(all_executions),
            "success": sum(1 for e in all_executions if e.status == "success"),
            "skipped": sum(1 for e in all_executions if e.status == "skipped"),
            "failed": sum(1 for e in all_executions if e.status == "failed"),
        },
        "impact": {
            "alerts_generated_by_automation": alerts_by_automation,
            "goal_warnings": goal_warnings,
            "cashflow_warnings": cashflow_warnings,
            "subscription_payments_approaching": [
                {"name": s.display_name, "next_due": s.next_due.isoformat(), "avg_amount": s.avg_amount}
                for s in due_soon[:5]
            ],
            "top_triggered_rules": top_rules,
            "recent_activity": recent_activity,
        },
        "unresolved_alerts": unresolved,
        "subscriptions_detected": sum(1 for s in subs if not s.is_confirmed),
        "subscriptions_confirmed": sum(1 for s in subs if s.is_confirmed),
        "payments_due_within_7_days": len(due_soon),
        "reports_saved": len(reports),
        "latest_report_periods": latest_periods,
        "scheduler": scheduler.status(),
        "catalog": {
            "conditions": condition_catalog(),
            "actions": action_catalog(),
        },
    }


# ── Rules CRUD ────────────────────────────────────────────────────────────────

@router.get("/rules")
def list_rules(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rules = (
        db.query(AutomationRule)
        .filter(AutomationRule.user_id == current_user.id)
        .order_by(AutomationRule.created_at.desc())
        .all()
    )
    return [_rule_out(db, r) for r in rules]


@router.post("/rules", status_code=201)
def create_rule(
    payload: RuleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _validate_goal(db, current_user, payload.goal_id)

    rule = AutomationRule(
        user_id=current_user.id,
        name=payload.name,
        description=(payload.description or "")[:2000] or None,
        trigger_type=payload.trigger_type,
        event_type=payload.event_type,
        schedule=payload.schedule,
        condition_type=payload.condition_type,
        threshold=payload.threshold,
        goal_id=payload.goal_id,
        action_type=payload.action_type,
        status="active",
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    log_event(db, "automation_rule_created", f"Rule '{rule.name}' ({rule.condition_type} → {rule.action_type})",
              user_id=current_user.id)
    return _rule_out(db, rule)


@router.patch("/rules/{rule_id}")
def update_rule(
    rule_id: int,
    payload: RuleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rule = _get_rule(db, current_user, rule_id)
    fields = payload.model_dump(exclude_unset=True)
    if "goal_id" in fields:
        _validate_goal(db, current_user, fields["goal_id"])

    # Full-configuration validation: the merged rule must pass the same
    # creation checks (threshold bounds, trigger shape, condition/action fit).
    merged = {
        "name": fields.get("name", rule.name),
        "description": fields.get("description", rule.description),
        "trigger_type": rule.trigger_type,
        "event_type": fields.get("event_type", rule.event_type),
        "schedule": fields.get("schedule", rule.schedule),
        "condition_type": rule.condition_type,
        "threshold": fields.get("threshold", rule.threshold),
        "goal_id": fields.get("goal_id", rule.goal_id),
        "action_type": rule.action_type,
    }
    try:
        RuleCreate.model_validate(merged)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    for key, value in fields.items():
        setattr(rule, key, value)
    db.commit()
    db.refresh(rule)
    log_event(db, "automation_rule_updated", f"Rule '{rule.name}' updated ({', '.join(fields.keys())})",
              user_id=current_user.id)
    return _rule_out(db, rule)


@router.delete("/rules/{rule_id}", status_code=204)
def delete_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rule = _get_rule(db, current_user, rule_id)
    name = rule.name
    db.delete(rule)
    db.commit()
    log_event(db, "automation_rule_deleted", f"Rule '{name}' deleted", user_id=current_user.id)


@router.post("/rules/{rule_id}/run")
def run_rule_now(
    rule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rule = _get_rule(db, current_user, rule_id)
    execution = run_rule(db, current_user, rule, "manual")
    log_event(db, "automation_rule_run", f"Manual run of '{rule.name}' → {execution.status}",
              user_id=current_user.id)
    return {
        "status": execution.status,
        "detail": execution.detail,
        "error": execution.error,
        "already_executed_today": execution.created_at is not None
        and execution.dedupe_key == f"rule:{rule.id}:manual:{date.today().isoformat()}",
        "execution": {
            "id": execution.id, "status": execution.status, "triggered_by": execution.triggered_by,
            "detail": execution.detail, "error": execution.error,
            "created_at": execution.created_at.isoformat() if execution.created_at else None,
        },
    }


@router.get("/rules/{rule_id}/executions")
def rule_executions(
    rule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rule = _get_rule(db, current_user, rule_id)
    rows = (
        db.query(AutomationExecution)
        .filter(AutomationExecution.rule_id == rule.id)
        .order_by(AutomationExecution.created_at.desc())
        .limit(50)
        .all()
    )
    return [_execution_out(e, rule.name) for e in rows]


def _execution_out(e: AutomationExecution, rule_name: str) -> dict:
    details = None
    if e.details_json:
        try:
            details = json.loads(e.details_json)
        except Exception:
            details = None
    return {
        "id": e.id, "rule_id": e.rule_id, "rule_name": rule_name,
        "status": e.status, "triggered_by": e.triggered_by,
        "detail": e.detail, "error": e.error, "details": details,
        "created_at": e.created_at,
    }


@router.get("/executions")
def list_executions(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    limit = max(1, min(limit, 200))
    rows = (
        db.query(AutomationExecution, AutomationRule.name)
        .join(AutomationRule, AutomationRule.id == AutomationExecution.rule_id)
        .filter(AutomationExecution.user_id == current_user.id)
        .order_by(AutomationExecution.created_at.desc())
        .limit(limit)
        .all()
    )
    return [_execution_out(e, name) for e, name in rows]


# ── Subscriptions ──────────────────────────────────────────────────────────────

@router.get("/subscriptions")
def get_subscriptions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_subscriptions(db, current_user)


@router.post("/subscriptions/sync")
def sync_subscriptions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = sync_subscription_reviews(db, current_user)
    log_event(db, "subscription_sync", f"Recomputed {len(rows)} recurring-payment predictions",
              user_id=current_user.id)
    return {"count": len(rows), "items": rows}


@router.post("/subscriptions/{sub_id}/review")
def review_subscription(
    sub_id: int,
    payload: SubscriptionReviewIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    confirm = payload.confirm
    row = (
        db.query(SubscriptionReview)
        .filter(SubscriptionReview.id == sub_id, SubscriptionReview.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Subscription not found")
    row.is_reviewed = True
    row.reviewed_at = datetime.utcnow()
    if confirm is not None:
        row.is_confirmed = confirm
    db.commit()
    log_event(db, "subscription_reviewed",
              f"{row.display_name}: reviewed" + (f", confirmed={confirm}" if confirm is not None else ""),
              user_id=current_user.id)
    s = row
    return {
        "id": s.id, "display_name": s.display_name, "is_reviewed": bool(s.is_reviewed),
        "is_confirmed": bool(s.is_confirmed), "reviewed_at": s.reviewed_at.isoformat() if s.reviewed_at else None,
        "detected": True, "confirmed_subscription": bool(s.is_confirmed),
    }


# ── Automated reports ──────────────────────────────────────────────────────────

@router.get("/reports")
def automation_reports(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_reports(db, current_user)


@router.get("/reports/{report_id}")
def automation_report_detail(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = (
        db.query(GeneratedReport)
        .filter(GeneratedReport.id == report_id, GeneratedReport.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    try:
        payload = json.loads(row.payload_json)
    except Exception:
        payload = {}
    return {
        "id": row.id, "period_type": row.period_type, "period_key": row.period_key,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "payload": payload,
    }


@router.post("/reports/generate")
def generate_report(
    payload: GenerateReportIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    period_type = payload.period_type
    force = payload.force
    result = generate_period_report(db, current_user, period_type, force=force)
    log_event(db, "automation_report_generated", f"{period_type} report generated (created={result['created']})",
              user_id=current_user.id)
    return result


# ── Evaluation & scheduler ────────────────────────────────────────────────────

@router.post("/evaluate")
def evaluate_now(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run the same scheduled evaluation the background scheduler performs."""
    result = evaluate_user(db, current_user)
    log_event(db, "automation_evaluated",
              f"Scheduled evaluation: rules={result['rules_executed']} reports={result['reports_generated']} alerts={result['new_alerts']}",
              user_id=current_user.id)
    return result


@router.get("/scheduler")
def scheduler_status():
    return scheduler.status()


@router.post("/event")
def trigger_event(
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    event_type = payload.get("event_type")
    if event_type not in EVENT_TYPES:
        raise HTTPException(status_code=422, detail=f"Unsupported event type; expected one of {EVENT_TYPES}")
    result = run_event(db, current_user, event_type, event_key=payload.get("event_key"))
    log_event(db, "automation_event", f"{event_type} rules evaluated: {result['rules_evaluated']}",
              user_id=current_user.id)
    return result
