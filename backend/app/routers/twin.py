"""Financial Digital Twin endpoints — simulate and save scenarios."""
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from app.database.database import get_db
from app.models.user import User
from app.models.financial import SimulationScenario
from app.routers.deps import get_current_user
from app.services.twin import run_twin_simulation, baseline_from_user
from app.schemas.intelligence import TwinScenarioIn, TwinSimulateResponse, TwinScenarioOut
from app.core.audit import log_event

router = APIRouter(prefix="/api/v1/twin", tags=["digital-twin"])


def _require_profile(user: User):
    if not user.financial_profile:
        raise HTTPException(status_code=400, detail="Set up your financial profile before simulating.")
    return baseline_from_user(user)


@router.post("/simulate", response_model=TwinSimulateResponse)
def simulate_twin(
    payload: TwinScenarioIn,
    current_user: User = Depends(get_current_user),
):
    baseline = _require_profile(current_user)
    result = run_twin_simulation(baseline, payload.model_dump())
    return TwinSimulateResponse(
        scenario_name=payload.name,
        months=result["months"],
        baseline=result["baseline"],
        scenario=result["scenario"],
        goal_impacts=result["goal_impacts"],
        health_factor_deltas=result["health_factor_deltas"],
        notes=result["notes"],
    )


@router.post("/scenarios", response_model=TwinScenarioOut, status_code=201)
def save_scenario(
    payload: TwinScenarioIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_profile(current_user)
    assumptions = payload.model_dump(exclude={"name"})
    result = run_twin_simulation(baseline_from_user(current_user), assumptions)
    scenario = SimulationScenario(
        user_id=current_user.id,
        name=(payload.name or "Untitled scenario").strip()[:80],
        months=payload.months,
        assumptions_json=json.dumps(assumptions),
        result_json=json.dumps(result),
    )
    db.add(scenario)
    db.commit()
    db.refresh(scenario)
    log_event(db, "scenario_saved", f"Saved digital twin scenario '{scenario.name}'", user_id=current_user.id)
    return TwinScenarioOut(
        id=scenario.id, name=scenario.name, months=scenario.months,
        assumptions=assumptions, result=result, created_at=scenario.created_at,
    )


@router.get("/scenarios", response_model=List[TwinScenarioOut])
def list_scenarios(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(SimulationScenario)
        .filter(SimulationScenario.user_id == current_user.id)
        .order_by(SimulationScenario.created_at.desc())
        .all()
    )
    out = []
    for s in rows:
        try:
            assumptions = json.loads(s.assumptions_json)
            result = json.loads(s.result_json)
        except Exception:
            continue
        out.append(TwinScenarioOut(
            id=s.id, name=s.name, months=s.months, assumptions=assumptions,
            result=result, created_at=s.created_at,
        ))
    return out


@router.delete("/scenarios/{scenario_id}", status_code=204)
def delete_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = (
        db.query(SimulationScenario)
        .filter(SimulationScenario.id == scenario_id, SimulationScenario.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Scenario not found")
    db.delete(row)
    db.commit()
