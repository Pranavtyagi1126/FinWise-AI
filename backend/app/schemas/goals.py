"""Schemas for savings goals, contributions and emergency fund calculations."""
from pydantic import BaseModel, field_validator
from typing import Optional, List
from datetime import date, datetime


class GoalCreate(BaseModel):
    name: str
    target_amount: float
    current_amount: float = 0.0
    monthly_contribution: float = 0.0
    target_date: Optional[date] = None
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def name_ok(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Goal name cannot be empty")
        return v.strip()

    @field_validator("target_amount")
    @classmethod
    def positive_target(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Target amount must be positive")
        return v


class GoalUpdate(BaseModel):
    name: Optional[str] = None
    target_amount: Optional[float] = None
    current_amount: Optional[float] = None
    monthly_contribution: Optional[float] = None
    target_date: Optional[date] = None
    is_active: Optional[bool] = None


class GoalOut(BaseModel):
    id: int
    name: str
    target_amount: float
    current_amount: float
    monthly_contribution: float
    target_date: Optional[date] = None
    is_active: bool
    created_at: datetime
    progress_pct: float = 0.0
    required_monthly: Optional[float] = None
    months_to_complete: Optional[float] = None
    projected_completion: Optional[date] = None

    model_config = {"from_attributes": True}


class ContributionCreate(BaseModel):
    amount: float
    note: Optional[str] = None

    @field_validator("amount")
    @classmethod
    def positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Contribution must be positive")
        return v


class ContributionOut(BaseModel):
    id: int
    goal_id: int
    amount: float
    note: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class EmergencyFundCalcOut(BaseModel):
    target_amount: float
    current_amount: float
    funding_gap: float
    required_monthly_contribution: float
    estimated_months_to_target: Optional[float]
    explanation: str
