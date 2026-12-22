"""Savings goals CRUD, contributions and emergency-fund calculator endpoints."""
from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from app.database.database import get_db
from app.models.user import User
from app.models.financial import SavingsGoal, SavingsContribution
from app.routers.deps import get_current_user
from app.services.calculator import calculate_base_surplus, months_to_goal
from app.services.automation import run_event
from app.schemas.goals import GoalCreate, GoalUpdate, GoalOut, ContributionCreate, ContributionOut, EmergencyFundCalcOut

router = APIRouter(prefix="/api/v1/goals", tags=["goals"])


def _goal_out(db: Session, user: User, g: SavingsGoal) -> GoalOut:
    pct = min(100.0, (g.current_amount / g.target_amount * 100) if g.target_amount else 0.0)
    m = months_to_goal(g.target_amount, g.current_amount, g.monthly_contribution) if g.monthly_contribution > 0 else None
    projected = None
    required = None
    if g.target_date:
        months_left = max((g.target_date - date.today()).days / 30.0, 0.1)
        remaining = max(g.target_amount - g.current_amount, 0.0)
        required = round(remaining / months_left, 2)
    elif m is not None:
        projected = date.today() + timedelta(days=float(m) * 30)
    return GoalOut(
        id=g.id, name=g.name, target_amount=g.target_amount, current_amount=g.current_amount,
        monthly_contribution=g.monthly_contribution, target_date=g.target_date, is_active=g.is_active,
        created_at=g.created_at, progress_pct=round(pct, 1), required_monthly=required,
        months_to_complete=m, projected_completion=projected,
    )


@router.get("", response_model=List[GoalOut])
def list_goals(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return [_goal_out(db, current_user, g) for g in current_user.savings_goals]


@router.post("", response_model=GoalOut, status_code=201)
def create_goal(
    payload: GoalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    g = SavingsGoal(user_id=current_user.id, **payload.model_dump())
    db.add(g)
    db.commit()
    db.refresh(g)
    run_event(db, current_user, "goal_updated", event_key=f"goal_create:{g.id}")
    return _goal_out(db, current_user, g)


@router.patch("/{goal_id}", response_model=GoalOut)
def update_goal(
    goal_id: int,
    payload: GoalUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    g = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not g:
        raise HTTPException(status_code=404, detail="Goal not found")
    data = payload.model_dump(exclude_unset=True)
    if "target_amount" in data and data["target_amount"] is not None and data["target_amount"] <= 0:
        raise HTTPException(status_code=422, detail="Target amount must be positive")
    for k, v in data.items():
        setattr(g, k, v)
    db.commit()
    db.refresh(g)
    run_event(db, current_user, "goal_updated", event_key=f"goal_update:{g.id}")
    return _goal_out(db, current_user, g)


@router.delete("/{goal_id}", status_code=204)
def delete_goal(
    goal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    g = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not g:
        raise HTTPException(status_code=404, detail="Goal not found")
    db.delete(g)
    db.commit()
    run_event(db, current_user, "goal_updated", event_key=f"goal_delete:{goal_id}")


@router.post("/{goal_id}/contributions", response_model=ContributionOut, status_code=201)
def add_contribution(
    goal_id: int,
    payload: ContributionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    g = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not g:
        raise HTTPException(status_code=404, detail="Goal not found")
    c = SavingsContribution(
        user_id=current_user.id, goal_id=g.id, amount=payload.amount, note=payload.note,
    )
    g.current_amount = (g.current_amount or 0.0) + payload.amount
    db.add(c)
    db.commit()
    db.refresh(c)
    run_event(db, current_user, "goal_updated", event_key=f"contribution:{c.id}")
    return c


@router.get("/{goal_id}/contributions", response_model=List[ContributionOut])
def list_contributions(
    goal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    g = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)
        .first()
    )
    if not g:
        raise HTTPException(status_code=404, detail="Goal not found")
    return (
        db.query(SavingsContribution)
        .filter(SavingsContribution.goal_id == g.id)
        .order_by(SavingsContribution.created_at.desc())
        .all()
    )


@router.get("/emergency-fund", response_model=EmergencyFundCalcOut)
def emergency_fund(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = current_user.financial_profile
    if not profile:
        raise HTTPException(status_code=400, detail="Set up your financial profile first.")
    commitments_total = sum(c.amount for c in current_user.commitments)
    essentials = profile.fixed_expenses + commitments_total
    surplus = calculate_base_surplus(profile.monthly_income, profile.fixed_expenses, commitments_total)
    target = essentials * 6
    gap = max(target - profile.current_savings, 0.0)
    months_to_target = (gap / surplus) if (surplus > 0 and gap > 0) else (0.0 if gap == 0 else None)
    return EmergencyFundCalcOut(
        target_amount=round(target, 2),
        current_amount=profile.current_savings,
        funding_gap=round(gap, 2),
        required_monthly_contribution=round(gap / 12, 2) if gap > 0 else 0.0,
        estimated_months_to_target=months_to_target,
        explanation=(
            "Target = 6 × essential monthly outflow (fixed expenses + recurring commitments). "
            "The funding gap is target minus current savings; months-to-target divides that gap by your "
            "monthly surplus, and the required monthly contribution spreads the gap over 12 months."
        ),
    )
