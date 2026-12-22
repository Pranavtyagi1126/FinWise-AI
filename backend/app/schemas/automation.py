"""Schemas for the automation engine API (rules, executions, subscriptions, reports)."""
from pydantic import BaseModel, field_validator, model_validator
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime, date


CONDITION_CODES = Literal[
    "monthly_spending_over", "savings_rate_below", "goal_behind_schedule",
    "unusual_transaction_detected", "predicted_balance_below", "emi_burden_over",
    "emergency_coverage_below", "expense_increase_over",
]
ACTION_CODES = Literal[
    "generate_alert", "generate_recommendation", "recalculate_goal_contribution",
    "flag_for_review", "warn_cash_shortage",
]
TRIGGER_TYPES = Literal["event", "scheduled"]
EVENT_CODES = Literal["transaction_imported", "transactions_cleared", "profile_updated", "goal_updated"]
SCHEDULE_CODES = Literal["weekly", "monthly"]
STATUS_CODES = Literal["active", "paused", "disabled"]


class RuleCreate(BaseModel):
    name: str
    description: Optional[str] = None
    trigger_type: TRIGGER_TYPES
    event_type: Optional[EVENT_CODES] = None
    schedule: Optional[SCHEDULE_CODES] = None
    condition_type: CONDITION_CODES
    threshold: Optional[float] = None
    goal_id: Optional[int] = None
    action_type: ACTION_CODES

    @field_validator("name")
    @classmethod
    def name_ok(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Rule name cannot be empty")
        return v.strip()[:120]

    @model_validator(mode="after")
    def validate_shape(self):
        from app.services.automation.conditions import CONDITIONS
        from app.services.automation.actions import COMPATIBLE_ACTIONS

        if self.trigger_type == "event" and not self.event_type:
            raise ValueError("event_type is required for event-triggered rules")
        if self.trigger_type == "scheduled" and not self.schedule:
            raise ValueError("schedule is required for scheduled rules")

        spec = CONDITIONS.get(self.condition_type)
        if spec is None:
            raise ValueError("Unsupported condition type")
        if spec["needs_threshold"]:
            if self.threshold is None:
                raise ValueError(f"A threshold ({spec['threshold_label']}) is required for this condition")
            if self.condition_type in ("monthly_spending_over", "predicted_balance_below"):
                if self.threshold <= 0:
                    raise ValueError("Money thresholds must be positive")
            if self.condition_type in ("savings_rate_below", "emi_burden_over", "expense_increase_over"):
                if not 0 < self.threshold <= 100:
                    raise ValueError("Percentage thresholds must be between 0 and 100")
            if self.condition_type == "emergency_coverage_below":
                if not 0 <= self.threshold <= 24:
                    raise ValueError("Coverage threshold must be between 0 and 24 months")

        if self.action_type not in COMPATIBLE_ACTIONS.get(self.condition_type, []):
            raise ValueError(
                f"Action “{self.action_type}” is not compatible with condition “{self.condition_type}”; "
                f"choose one of: {', '.join(COMPATIBLE_ACTIONS.get(self.condition_type, []))}"
            )
        return self


class RuleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[STATUS_CODES] = None
    threshold: Optional[float] = None
    schedule: Optional[SCHEDULE_CODES] = None
    event_type: Optional[EVENT_CODES] = None
    goal_id: Optional[int] = None

    @field_validator("name")
    @classmethod
    def name_ok(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v.strip():
            raise ValueError("Rule name cannot be empty")
        return v.strip()[:120] if v else v

    @field_validator("threshold")
    @classmethod
    def threshold_ok(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and v < 0:
            raise ValueError("Threshold cannot be negative")
        return v


class RuleOut(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    trigger_type: str
    event_type: Optional[str] = None
    schedule: Optional[str] = None
    condition_type: str
    threshold: Optional[float] = None
    goal_id: Optional[int] = None
    action_type: str
    status: str
    last_run_at: Optional[datetime] = None
    created_at: datetime
    execution_count: int = 0
    last_execution_status: Optional[str] = None

    model_config = {"from_attributes": True}


class ExecutionOut(BaseModel):
    id: int
    rule_id: int
    rule_name: str
    status: str
    triggered_by: str
    detail: Optional[str] = None
    error: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SubscriptionOut(BaseModel):
    id: int
    display_name: str
    avg_amount: float
    monthly_cost: float
    annual_cost: float
    occurrences: int
    months_seen: int
    last_seen: Optional[date] = None
    next_due: Optional[date] = None
    interval_days: int
    potential_duplicate_of: Optional[str] = None
    is_reviewed: bool
    is_confirmed: bool
    reviewed_at: Optional[datetime] = None
    detected: bool = True
    confirmed_subscription: bool = False


class SubscriptionReviewIn(BaseModel):
    confirm: Optional[bool] = None   # None → mark reviewed only


class GeneratedReportOut(BaseModel):
    id: int
    period_type: str
    period_key: str
    created_at: Optional[datetime] = None
    payload: Dict[str, Any] = {}


class GenerateReportIn(BaseModel):
    period_type: Literal["weekly", "monthly"]
    force: bool = False


class EvaluateResponse(BaseModel):
    rules_executed: int
    reports_generated: int
    new_alerts: int


class SchedulerStatus(BaseModel):
    running: bool
    enabled: bool
    interval_minutes: int
    started_at: Optional[str] = None
    last_tick: Optional[str] = None
    ticks: int
    last_error: Optional[str] = None
    note: str


class AutomationOverview(BaseModel):
    rules_total: int
    rules_active: int
    rules_paused: int
    rules_disabled: int
    executions_30d: Dict[str, int]
    unresolved_alerts: int
    subscriptions_detected: int
    subscriptions_confirmed: int
    payments_due_within_7_days: int
    reports_saved: int
    latest_report_periods: Dict[str, Optional[str]]
    scheduler: SchedulerStatus
    catalog: Dict[str, List[Dict[str, Any]]]
