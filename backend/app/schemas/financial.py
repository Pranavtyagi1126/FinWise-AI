from pydantic import BaseModel, field_validator
from typing import Optional, List
from datetime import datetime, date


# ── Financial Profile ────────────────────────────────────────────────────────

class CommitmentBase(BaseModel):
    name: str
    amount: float
    category: str = "other"


class CommitmentCreate(CommitmentBase):
    pass


class CommitmentOut(CommitmentBase):
    id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class SavingsGoalBase(BaseModel):
    name: str
    target_amount: float
    current_amount: float = 0.0
    monthly_contribution: float = 0.0
    target_date: Optional[date] = None


class SavingsGoalCreate(SavingsGoalBase):
    pass


class SavingsGoalOut(SavingsGoalBase):
    id: int
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class BaselineIn(BaseModel):
    monthly_income: float
    fixed_expenses: float
    current_savings: float
    minimum_buffer: float
    commitments: List[CommitmentCreate] = []
    savings_goals: List[SavingsGoalCreate] = []

    @field_validator("monthly_income", "fixed_expenses", "current_savings", "minimum_buffer")
    @classmethod
    def non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError("Value cannot be negative")
        return v


class BaselineOut(BaseModel):
    monthly_income: float
    fixed_expenses: float
    current_savings: float
    minimum_buffer: float
    monthly_surplus: float
    commitments: List[CommitmentOut] = []
    savings_goals: List[SavingsGoalOut] = []
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ── Purchase Simulation ───────────────────────────────────────────────────────

class SimulationRequest(BaseModel):
    item_name: str
    purchase_amount: float
    purchase_type: str          # "upfront", "emi", "subscription"
    emi_tenure: Optional[int] = None
    interest_rate: Optional[float] = None

    @field_validator("purchase_amount")
    @classmethod
    def positive_amount(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Purchase amount must be positive")
        return v

    @field_validator("purchase_type")
    @classmethod
    def valid_type(cls, v: str) -> str:
        if v not in ("upfront", "emi", "subscription"):
            raise ValueError("purchase_type must be upfront, emi, or subscription")
        return v

    @field_validator("emi_tenure")
    @classmethod
    def valid_tenure(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v < 1:
            raise ValueError("EMI tenure must be at least 1 month")
        return v


class ScenarioResult(BaseModel):
    name: str
    monthly_surplus: float
    monthly_emi: float
    cash_buffer_after: float
    total_interest: float
    months_to_goal: Optional[float]
    goal_delay_days: float
    affordability_risk: str      # "low", "medium", "high", "very_high"
    can_afford: bool
    notes: str


class SimulationResponse(BaseModel):
    item_name: str
    purchase_amount: float
    purchase_type: str
    emi_tenure: Optional[int]
    interest_rate: Optional[float]
    monthly_income: float
    base_surplus: float
    scenarios: List[ScenarioResult]
    recommended_scenario: str
    ai_explanation: str
    is_ai_generated: bool
    projection_months: List[dict]


# ── Decision Log ─────────────────────────────────────────────────────────────

class DecisionLogCreate(BaseModel):
    item_name: str
    purchase_amount: float
    purchase_type: str
    emi_tenure: Optional[int] = None
    interest_rate: Optional[float] = None
    simulation_result: Optional[str] = None
    final_decision: str
    ai_explanation: Optional[str] = None

    @field_validator("final_decision")
    @classmethod
    def valid_decision(cls, v: str) -> str:
        if v not in ("proceed", "modify", "delay", "skip"):
            raise ValueError("final_decision must be proceed, modify, delay, or skip")
        return v


class DecisionLogOut(BaseModel):
    id: int
    item_name: str
    purchase_amount: float
    purchase_type: str
    emi_tenure: Optional[int]
    interest_rate: Optional[float]
    final_decision: Optional[str]
    ai_explanation: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}
