"""Audit logging helper — records security-relevant events for the Security Center."""
from sqlalchemy.orm import Session
from app.models.financial import AuditEvent


def log_event(db: Session, event_type: str, detail: str = "", user_id=None, ip: str = "") -> None:
    try:
        db.add(AuditEvent(
            user_id=user_id,
            event_type=event_type,
            detail=(detail or "")[:2000],
            ip_address=(ip or "")[:64] or None,
        ))
        db.commit()
    except Exception:
        db.rollback()  # audit failures must never break the request path
