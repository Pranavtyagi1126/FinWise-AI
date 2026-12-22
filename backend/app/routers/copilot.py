"""AI Copilot endpoints — context-aware chat with persisted history."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from app.database.database import get_db
from app.models.user import User
from app.models.financial import ChatMessage, Transaction
from app.routers.deps import get_current_user
from app.services.health import health_score_from_user
from app.services.risk import build_risk_assessment
from app.services.ai_service import get_copilot_reply, build_copilot_context
from app.services.calculator import calculate_base_surplus
from app.schemas.copilot import CopilotMessageIn, CopilotMessageOut, CopilotReplyOut

router = APIRouter(prefix="/api/v1/copilot", tags=["copilot"])


def _context_for(db: Session, user: User) -> dict:
    profile = user.financial_profile
    commitments_total = sum(c.amount for c in user.commitments)
    surplus = calculate_base_surplus(
        profile.monthly_income, profile.fixed_expenses, commitments_total
    ) if profile else 0.0
    health = health_score_from_user(user)
    emi_total = sum(c.amount for c in user.commitments if c.category == "emi")
    risk = build_risk_assessment(
        profile.monthly_income if profile else 0, profile.fixed_expenses if profile else 0,
        commitments_total, profile.current_savings if profile else 0,
        profile.minimum_buffer if profile else 0,
        [{"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount,
          "monthly_contribution": g.monthly_contribution} for g in user.savings_goals if g.is_active],
        health.get("score"), emi_total=emi_total,
    )
    cat_totals = {}
    txns = db.query(Transaction).filter(Transaction.user_id == user.id).all()
    for t in txns:
        if t.txn_type == "expense":
            cat_totals[t.category] = cat_totals.get(t.category, 0.0) + float(t.amount)
    top = dict(sorted(cat_totals.items(), key=lambda kv: -kv[1])[:5])
    analytics_note = (
        f"{len(txns)} transactions tracked; largest tracked category: "
        f"{list(top.keys())[0] if top else 'none yet'}."
    )
    return build_copilot_context(
        health, risk,
        {
            "monthly_income": profile.monthly_income if profile else 0.0,
            "fixed_expenses": profile.fixed_expenses if profile else 0.0,
            "commitments_total": commitments_total,
            "current_savings": profile.current_savings if profile else 0.0,
            "minimum_buffer": profile.minimum_buffer if profile else 0.0,
            "monthly_surplus": surplus,
        },
        [{"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount,
          "monthly_contribution": g.monthly_contribution} for g in user.savings_goals if g.is_active],
        top,
        analytics_note,
    )


@router.post("/chat", response_model=CopilotReplyOut)
async def copilot_chat(
    payload: CopilotMessageIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    context = _context_for(db, current_user)
    history_rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(6)
        .all()
    )
    history = [{"role": h.role, "content": h.content} for h in reversed(history_rows)]

    result = await get_copilot_reply(payload.message, context, history)

    db.add(ChatMessage(user_id=current_user.id, role="user", content=payload.message))
    db.add(ChatMessage(user_id=current_user.id, role="assistant", content=result["reply"],
                       is_ai_generated=result["is_ai_generated"]))
    db.commit()
    return CopilotReplyOut(reply=result["reply"], is_ai_generated=result["is_ai_generated"])


@router.get("/history", response_model=List[CopilotMessageOut])
def copilot_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.created_at.asc())
        .limit(200)
        .all()
    )
    return rows


@router.delete("/history", status_code=204)
def clear_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    db.query(ChatMessage).filter(ChatMessage.user_id == current_user.id).delete()
    db.commit()


@router.get("/suggestions")
def suggestions(current_user: User = Depends(get_current_user)):
    """Deterministic suggested questions derived from the user's actual data state."""
    profile = current_user.financial_profile
    goals = [g for g in current_user.savings_goals if g.is_active]
    out = []
    if profile:
        out.append("Can I afford a large purchase right now?")
        out.append("How can I improve my financial health score?")
        out.append("How much could I save in six months?")
        out.append("What happens if my salary decreases by 10%?")
        out.append("Why is my financial risk classified the way it is?")
    if goals:
        out.append(f"How can I reach my “{goals[0].name}” goal faster?")
    out.append("Which expenses should I reduce first?")
    return {"suggestions": out[:8]}
