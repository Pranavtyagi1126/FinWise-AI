"""
POST /api/v1/decisions/simulate  — run simulation
POST /api/v1/decisions/log       — save a decision
GET  /api/v1/decisions/log       — list decisions
"""
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.database import get_db
from app.models.user import User
from app.models.financial import DecisionLog
from app.schemas.financial import (
    SimulationRequest, SimulationResponse, ScenarioResult,
    DecisionLogCreate, DecisionLogOut,
)
from app.routers.deps import get_current_user
from app.services.calculator import (
    simulate_scenarios, choose_recommended,
    calculate_base_surplus, build_projection,
)
from app.services.ai_service import get_ai_explanation
from typing import List

router = APIRouter(prefix="/api/v1/decisions", tags=["decisions"])


@router.post("/simulate", response_model=SimulationResponse)
async def simulate(
    payload: SimulationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = current_user.financial_profile
    if not profile:
        raise HTTPException(
            status_code=400,
            detail="Please set up your financial profile first (POST /api/v1/baseline)",
        )

    commitments_total = sum(c.amount for c in current_user.commitments)
    base_surplus = calculate_base_surplus(
        profile.monthly_income,
        profile.fixed_expenses,
        commitments_total,
    )

    goals_data = [
        {
            "name": g.name,
            "target_amount": g.target_amount,
            "current_amount": g.current_amount,
            "monthly_contribution": g.monthly_contribution,
        }
        for g in current_user.savings_goals if g.is_active
    ]

    raw_scenarios = simulate_scenarios(
        monthly_income=profile.monthly_income,
        fixed_expenses=profile.fixed_expenses,
        commitments_total=commitments_total,
        current_savings=profile.current_savings,
        minimum_buffer=profile.minimum_buffer,
        purchase_amount=payload.purchase_amount,
        purchase_type=payload.purchase_type,
        emi_tenure=payload.emi_tenure,
        interest_rate=payload.interest_rate,
        savings_goals=goals_data,
    )

    recommended = choose_recommended(raw_scenarios)

    # Get AI or deterministic explanation
    ai_result = await get_ai_explanation(
        item_name=payload.item_name,
        purchase_amount=payload.purchase_amount,
        purchase_type=payload.purchase_type,
        monthly_income=profile.monthly_income,
        base_surplus=base_surplus,
        scenarios=raw_scenarios,
        recommended=recommended,
    )

    # Build 6-month projection for the recommended scenario
    rec_scenario = next((s for s in raw_scenarios if s["name"] == recommended), raw_scenarios[0])
    total_outflow = (
        profile.fixed_expenses
        + commitments_total
        + rec_scenario.get("monthly_emi", 0)
    )
    projection = build_projection(
        monthly_income=profile.monthly_income,
        monthly_outflow=total_outflow,
        current_savings=profile.current_savings,
        months=6,
    )

    scenarios_out = [ScenarioResult(**s) for s in raw_scenarios]

    return SimulationResponse(
        item_name=payload.item_name,
        purchase_amount=payload.purchase_amount,
        purchase_type=payload.purchase_type,
        emi_tenure=payload.emi_tenure,
        interest_rate=payload.interest_rate,
        monthly_income=profile.monthly_income,
        base_surplus=base_surplus,
        scenarios=scenarios_out,
        recommended_scenario=recommended,
        ai_explanation=ai_result["explanation"],
        is_ai_generated=ai_result["is_ai_generated"],
        projection_months=projection,
    )


@router.post("/log", response_model=DecisionLogOut, status_code=201)
def log_decision(
    payload: DecisionLogCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    log = DecisionLog(
        user_id=current_user.id,
        item_name=payload.item_name,
        purchase_amount=payload.purchase_amount,
        purchase_type=payload.purchase_type,
        emi_tenure=payload.emi_tenure,
        interest_rate=payload.interest_rate,
        simulation_result=payload.simulation_result,
        final_decision=payload.final_decision,
        ai_explanation=payload.ai_explanation,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


@router.get("/log", response_model=List[DecisionLogOut])
def get_decision_log(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(DecisionLog)
        .filter(DecisionLog.user_id == current_user.id)
        .order_by(DecisionLog.created_at.desc())
        .all()
    )
