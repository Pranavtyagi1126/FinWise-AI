"""Lightweight scheduler appropriate for a localhost deployment.

A single daemon thread started in the FastAPI lifespan evaluates, on a fixed
interval: scheduled automation rules, subscription due-date alerts, due
weekly/monthly reports and the existing on-demand alert rules. The scheduler
runs ONLY while the backend process runs — nothing executes when the
application is stopped, and no such claim is made anywhere in the product."""
import logging
import os
import threading
from datetime import datetime, timedelta
from typing import Dict, Any

from sqlalchemy.orm import Session

from app.core.config import settings

logger = logging.getLogger("finwise.automation.scheduler")

SCHEDULE_COOLDOWN_DAYS = {"weekly": 6, "monthly": 27}

LOCK_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
                         ".automation_scheduler.lock")


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError as exc:
        # On Windows a live foreign process raises PermissionError.
        return isinstance(exc, PermissionError)


class AutomationScheduler:
    def __init__(self):
        self._thread: threading.Thread or None = None
        self._stop = threading.Event()
        self._lock_pid: int or None = None
        self.started_at = None
        self.last_tick = None
        self.ticks = 0
        self.last_error = None
        self._lock = threading.Lock()

    # ── lifecycle ─────────────────────────────────────────────────────────────
    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return False
            # Cross-process guard: exactly one backend worker may run the
            # scheduler. Additional workers log and stay passive.
            try:
                if os.path.exists(LOCK_FILE):
                    with open(LOCK_FILE, "r") as fh:
                        other = int(fh.read().strip() or 0)
                    if other and _pid_alive(other):
                        self.last_error = (
                            f"Scheduler lock held by worker PID {other}; this worker runs without a scheduler. "
                            "Supported deployment: a single uvicorn worker."
                        )
                        logger.warning(self.last_error)
                        return False
                with open(LOCK_FILE, "w") as fh:
                    fh.write(str(os.getpid()))
                self._lock_pid = os.getpid()
            except OSError as exc:
                self.last_error = f"Scheduler lock unavailable: {exc}"
                logger.warning(self.last_error)
                return False

            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="finwise-automation", daemon=True)
            self._thread.start()
            self.started_at = datetime.utcnow()
            logger.info("Automation scheduler started (interval=%s minutes)", settings.automation_interval_minutes)
            return True

    def stop(self):
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=3)
        self._thread = None
        if self._lock_pid == os.getpid():
            try:
                os.remove(LOCK_FILE)
            except OSError:
                pass
            self._lock_pid = None
        logger.info("Automation scheduler stopped")

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def status(self) -> Dict[str, Any]:
        return {
            "running": self.running,
            "enabled": settings.automation_enabled,
            "interval_minutes": settings.automation_interval_minutes,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "last_tick": self.last_tick.isoformat() if self.last_tick else None,
            "ticks": self.ticks,
            "last_error": self.last_error,
            "deployment_mode": (
                "single-process backend — exactly one worker may own the scheduler lock; "
                "additional workers run without scheduling"
            ),
            "note": ("The scheduler evaluates automation only while the backend process is running; "
                     "nothing executes when the application is stopped."),
        }

    # ── execution ──────────────────────────────────────────────────────────────
    def _loop(self):
        interval = max(int(settings.automation_interval_minutes), 1) * 60
        while not self._stop.wait(interval):
            try:
                self.run_tick()
            except Exception as exc:  # keep the thread alive on any failure
                self.last_error = str(exc)[:500]
                logger.exception("Automation scheduler tick failed: %s", exc)

    def run_tick(self) -> Dict[str, Any]:
        """One synchronous evaluation pass over all users. Also used by tests."""
        from app.database.database import SessionLocal
        from app.models.user import User

        db: Session = SessionLocal()
        summary = {"users_evaluated": 0, "rules_executed": 0, "reports_generated": 0,
                   "alerts_created": 0, "errors": []}
        try:
            users = db.query(User).all()
            for user in users:
                if not user.financial_profile:
                    continue
                try:
                    result = evaluate_user(db, user)
                    summary["users_evaluated"] += 1
                    summary["rules_executed"] += result["rules_executed"]
                    summary["reports_generated"] += result["reports_generated"]
                    summary["alerts_created"] += result["new_alerts"]
                except Exception as exc:
                    db.rollback()
                    summary["errors"].append(f"user {user.id}: {str(exc)[:200]}")
                    logger.exception("Scheduled evaluation failed for user %s", user.id)
            self.last_tick = datetime.utcnow()
            self.ticks += 1
            return summary
        finally:
            db.close()


scheduler = AutomationScheduler()


def _scheduled_rule_due(rule) -> bool:
    if rule.last_run_at is None:
        return True
    cooldown = SCHEDULE_COOLDOWN_DAYS.get(rule.schedule or "", 6)
    return datetime.utcnow() - rule.last_run_at >= timedelta(days=cooldown)


def evaluate_user(db: Session, user) -> Dict[str, Any]:
    """Scheduled evaluation for one user. Reuses every existing engine."""
    from app.models.financial import AutomationRule, Notification
    from app.services.alerts_service import refresh_alerts
    from app.services.automation.engine import run_rule
    from app.services.automation.subscriptions import sync_subscription_reviews, alert_upcoming_payments
    from app.services.automation.reports_auto import generate_period_report

    sync_subscription_reviews(db, user)
    alerts_before = db.query(Notification).filter(Notification.user_id == user.id).count()

    rules_executed = 0
    rules = db.query(AutomationRule).filter(AutomationRule.user_id == user.id).all()
    for rule in rules:
        if rule.trigger_type != "scheduled" or rule.status != "active":
            continue
        if _scheduled_rule_due(rule):
            run_rule(db, user, rule, "scheduled")
            rules_executed += 1

    new_subscription_alerts = alert_upcoming_payments(db, user, days_ahead=7)

    reports_generated = 0
    for period_type in ("weekly", "monthly"):
        result = generate_period_report(db, user, period_type)
        if result.get("created"):
            reports_generated += 1

    refresh_alerts(db, user)
    alerts_after = db.query(Notification).filter(Notification.user_id == user.id).count()
    return {
        "rules_executed": rules_executed,
        "reports_generated": reports_generated,
        "new_alerts": max(alerts_after - alerts_before, 0) + new_subscription_alerts,
    }
