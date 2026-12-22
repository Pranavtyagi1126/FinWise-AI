"""Security Center endpoints — real account-security data and password change."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime

from app.database.database import get_db
from app.models.user import User
from app.models.financial import AuditEvent, Transaction, SimulationScenario, ChatMessage
from app.routers.deps import get_current_user
from app.core.security import verify_password, hash_password
from app.schemas.user import PasswordChange
from app.core.audit import log_event

router = APIRouter(prefix="/api/v1/security", tags=["security"])


@router.get("/overview")
def security_overview(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.user_id == current_user.id)
        .order_by(AuditEvent.created_at.desc())
        .limit(25)
        .all()
    )
    login_events = [e for e in events if e.event_type.startswith("login") or e.event_type == "password_changed"]

    data_scope = {
        "transactions": db.query(Transaction).filter(Transaction.user_id == current_user.id).count(),
        "saved_scenarios": db.query(SimulationScenario).filter(SimulationScenario.user_id == current_user.id).count(),
        "copilot_messages": db.query(ChatMessage).filter(ChatMessage.user_id == current_user.id).count(),
        "decision_logs": len(current_user.decisions),
    }

    recommendations = []
    if len(current_user.commitments) == 0:
        recommendations.append("Add your recurring commitments so projections reflect your real obligations.")
    if db.query(Transaction).filter(Transaction.user_id == current_user.id).count() == 0:
        recommendations.append("Import a statement CSV (or load labelled sample data) to enable transaction intelligence.")
    recommendations.append("Use a long, unique password mixing letters and numbers for this account.")

    return {
        "account": {
            "email": current_user.email,
            "name": current_user.name,
            "member_since": current_user.created_at.isoformat() if current_user.created_at else None,
        },
        "authentication": {
            "method": "JWT bearer tokens (HS256)",
            "password_storage": "bcrypt hashed passwords",
            "token_expiry_minutes": 4320,
            "rate_limiting": "In-memory per-IP limits on auth endpoints (30/min) and API routes (300/min)",
        },
        "recent_login_activity": [
            {"event": e.event_type, "detail": e.detail, "ip": e.ip_address,
             "at": e.created_at.isoformat() if e.created_at else None}
            for e in login_events[:10]
        ],
        "security_events": [
            {"event": e.event_type, "detail": e.detail, "ip": e.ip_address,
             "at": e.created_at.isoformat() if e.created_at else None}
            for e in events[:15]
        ],
        "data_isolation": {
            "enforced": True,
            "scoped_records": data_scope,
            "note": ("Every personal record is queried with an explicit user_id filter bound to the "
                     "authenticated token; cross-user access returns 404."),
        },
        "controls_actually_implemented": [
            "bcrypt password hashing",
            "JWT authentication with expiry",
            "Per-user data isolation on every personal record",
            "Pydantic input validation on all endpoints",
            "SQLAlchemy parameterised queries (no raw SQL string interpolation)",
            "CSV upload validation (extension, size, encoding, row limits)",
            "In-memory rate limiting on auth and API routes",
            "Audit logging of logins, uploads, password changes and scenario saves",
            "Automation audit trail covering rule create/update/delete, manual runs, evaluations, report generation and subscription reviews",
            "AI prompt-instruction resistance rules in the Copilot system prompt",
        ],
        "not_implemented": [
            "Multi-factor authentication",
            "Email verification / password reset email flow",
            "At-rest database encryption",
            "Outbound security alerting (email/SMS)",
        ],
        "recommendations": recommendations,
    }


@router.post("/change-password", status_code=204)
def change_password(
    payload: PasswordChange,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not verify_password(payload.current_password, current_user.hashed_password):
        log_event(db, "password_change_failed", "Incorrect current password", user_id=current_user.id,
                  ip=request.client.host if request.client else "")
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=422, detail="New password must differ from the current one")
    current_user.hashed_password = hash_password(payload.new_password)
    db.commit()
    log_event(db, "password_changed", "Password changed from Security Center", user_id=current_user.id,
              ip=request.client.host if request.client else "")
