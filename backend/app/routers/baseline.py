"""
POST /api/v1/baseline  — save financial profile + commitments + goals
GET  /api/v1/baseline  — load profile
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.database import get_db
from app.models.user import User
from app.models.financial import FinancialProfile, RecurringCommitment, SavingsGoal
from app.schemas.financial import BaselineIn, BaselineOut, CommitmentOut, SavingsGoalOut
from app.routers.deps import get_current_user
from app.services.calculator import calculate_base_surplus
from app.services.automation import run_event

router = APIRouter(prefix="/api/v1/baseline", tags=["baseline"])


def _total_commitments(user: User) -> float:
    return sum(c.amount for c in user.commitments)


@router.get("", response_model=BaselineOut)
def get_baseline(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = current_user.financial_profile
    if not profile:
        raise HTTPException(status_code=404, detail="Financial profile not set up yet")

    surplus = calculate_base_surplus(
        profile.monthly_income,
        profile.fixed_expenses,
        _total_commitments(current_user),
    )
    return BaselineOut(
        monthly_income=profile.monthly_income,
        fixed_expenses=profile.fixed_expenses,
        current_savings=profile.current_savings,
        minimum_buffer=profile.minimum_buffer,
        monthly_surplus=surplus,
        commitments=[CommitmentOut.model_validate(c) for c in current_user.commitments],
        savings_goals=[SavingsGoalOut.model_validate(g) for g in current_user.savings_goals],
        updated_at=profile.updated_at,
    )


@router.post("", response_model=BaselineOut)
def save_baseline(
    payload: BaselineIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Upsert financial profile
    profile = current_user.financial_profile
    if not profile:
        profile = FinancialProfile(user_id=current_user.id)
        db.add(profile)

    profile.monthly_income = payload.monthly_income
    profile.fixed_expenses = payload.fixed_expenses
    profile.current_savings = payload.current_savings
    profile.minimum_buffer = payload.minimum_buffer

    # Replace commitments
    db.query(RecurringCommitment).filter(RecurringCommitment.user_id == current_user.id).delete()
    for c in payload.commitments:
        db.add(RecurringCommitment(
            user_id=current_user.id,
            name=c.name,
            amount=c.amount,
            category=c.category,
        ))

    # Replace savings goals
    db.query(SavingsGoal).filter(SavingsGoal.user_id == current_user.id).delete()
    for g in payload.savings_goals:
        db.add(SavingsGoal(
            user_id=current_user.id,
            name=g.name,
            target_amount=g.target_amount,
            current_amount=g.current_amount,
            monthly_contribution=g.monthly_contribution,
            target_date=g.target_date,
            is_active=True,
        ))


    db.commit()
    db.refresh(profile)
    db.refresh(current_user)
    run_event(db, current_user, "profile_updated", event_key=None)

    commitments_total = sum(c.amount for c in payload.commitments)
    surplus = calculate_base_surplus(
        payload.monthly_income,
        payload.fixed_expenses,
        commitments_total,
    )

    return BaselineOut(
        monthly_income=profile.monthly_income,
        fixed_expenses=profile.fixed_expenses,
        current_savings=profile.current_savings,
        minimum_buffer=profile.minimum_buffer,
        monthly_surplus=surplus,
        commitments=[CommitmentOut.model_validate(c) for c in current_user.commitments],
        savings_goals=[SavingsGoalOut.model_validate(g) for g in current_user.savings_goals],
        updated_at=profile.updated_at,
    )
