"""Schemas for the intelligence modules: health score, risk, recommendations, twin."""
from pydantic import BaseModel, field_validator
from typing import Optional, List, Dict, Any


# ── Financial Health Score ────────────────────────────────────────────────────

class HealthFactor(BaseModel):
    code: str
    name: str
    weight: int
    measured: str
    points: float
    status: str
    explanation: str


class HealthScoreOut(BaseModel):
    score: Optional[int]
    classification: str
    factors: List[HealthFactor] = []
    methodology: str
    monthly_surplus: float = 0.0
    savings_rate_pct: Optional[float] = None
    emergency_coverage_months: Optional[float] = None
    emi_burden_pct: Optional[float] = None
    expense_ratio_pct: Optional[float] = None


class RiskIndicator(BaseModel):
    code: str
    title: str
    severity: str
    status: str
    reason: str
    recommended_action: str
    estimated_impact: str = ""


class RiskAssessmentOut(BaseModel):
    classification: str
    indicator_count: int
    indicators: List[RiskIndicator]
    priority_order: List[str] = []
    health_score: Optional[int] = None
    methodology: str


class RecommendationOut(BaseModel):
    title: str
    priority: str
    reason: str
    supporting_data: List[str]
    estimated_impact: str
    expected_benefit: str
    assumptions: List[str]
    next_action: str


# ── Digital Twin ───────────────────────────────────────────────────────────────

class TwinScenarioIn(BaseModel):
    name: Optional[str] = None
    months: int = 12

    income_override: Optional[float] = None
    income_change_pct: Optional[float] = None
    additional_income: float = 0.0
    expense_override: Optional[float] = None
    additional_expense: float = 0.0
    extra_recurring: float = 0.0

    additional_emi_amount: float = 0.0
    additional_emi_tenure: int = 12
    additional_emi_rate: float = 0.0

    emergency_expense: float = 0.0

    purchase_amount: float = 0.0
    purchase_mode: str = "upfront"
    purchase_emi_tenure: int = 12
    purchase_emi_rate: float = 0.0

    @field_validator("months")
    @classmethod
    def valid_months(cls, v: int) -> int:
        if v not in (3, 6, 12, 24, 36):
            raise ValueError("months must be one of 3, 6, 12, 24, 36")
        return v

    @field_validator("purchase_mode")
    @classmethod
    def valid_mode(cls, v: str) -> str:
        if v not in ("upfront", "emi"):
            raise ValueError("purchase_mode must be upfront or emi")
        return v

    @field_validator("income_change_pct")
    @classmethod
    def sane_pct(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and abs(v) > 100:
            raise ValueError("income_change_pct must be between -100 and 100")
        return v

    model_config = {"extra": "forbid"}


class TwinScenarioOut(BaseModel):
    id: int
    name: str
    months: int
    assumptions: Dict[str, Any]
    result: Dict[str, Any]
    created_at: Any


class TwinSimulateResponse(BaseModel):
    scenario_name: Optional[str]
    months: int
    baseline: Dict[str, Any]
    scenario: Dict[str, Any]
    goal_impacts: List[Dict[str, Any]]
    health_factor_deltas: List[Dict[str, Any]]
    notes: str


# ── Insights summary (dashboard bundle) ────────────────────────────────────────

class UpcomingObligation(BaseModel):
    name: str
    amount: float
    category: str


class GoalProgress(BaseModel):
    id: int
    name: str
    target_amount: float
    current_amount: float
    monthly_contribution: float
    target_date: Optional[str] = None
    progress_pct: float
    required_monthly: Optional[float] = None
    months_to_complete: Optional[float] = None


class EmergencyFundOut(BaseModel):
    target_amount: float
    current_amount: float
    funding_gap: float
    required_monthly_contribution: float
    estimated_months_to_target: Optional[float] = None
    explanation: str


class InsightsSummaryOut(BaseModel):
    profile_ready: bool
    monthly_income: float = 0.0
    monthly_expenses: float = 0.0
    monthly_surplus: float = 0.0
    current_savings: float = 0.0
    savings_rate_pct: float = 0.0
    total_commitments: float = 0.0
    upcoming_obligations: List[UpcomingObligation] = []
    emergency_fund: Optional[EmergencyFundOut] = None
    health: HealthScoreOut
    risk: RiskAssessmentOut
    goals: List[GoalProgress] = []
    recommendations: List[RecommendationOut] = []
    transaction_summary: Dict[str, Any] = {}
    analytics: Dict[str, Any] = {}
    unread_alerts: int = 0
