"""Automation endpoints — smart alerts stored as in-app notifications."""
import json
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from datetime import datetime

from app.database.database import get_db
from app.models.user import User
from app.models.financial import Notification
from app.routers.deps import get_current_user
from app.services.alerts_service import refresh_alerts

router = APIRouter(prefix="/api/v1/alerts", tags=["automation"])


class NotificationOut(BaseModel):
    id: int
    type: str
    title: str
    message: str
    priority: str
    recommended_action: Optional[str] = None
    figures: Optional[Dict[str, Any]] = None
    is_read: bool
    is_resolved: bool
    resolved_at: Optional[datetime] = None
    created_at: datetime


class RefreshReport(BaseModel):
    new_alerts: int
    total_alerts: int


def _out(n: Notification) -> NotificationOut:
    figures = None
    if n.figures_json:
        try:
            figures = json.loads(n.figures_json)
        except Exception:
            figures = None
    return NotificationOut(
        id=n.id, type=n.type, title=n.title, message=n.message, priority=n.priority,
        recommended_action=n.recommended_action, figures=figures,
        is_read=bool(n.is_read), is_resolved=bool(n.is_resolved),
        resolved_at=n.resolved_at, created_at=n.created_at,
    )


@router.get("", response_model=List[NotificationOut])
def list_alerts(
    unread_only: bool = False,
    unresolved_only: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Notification).filter(Notification.user_id == current_user.id)
    if unread_only:
        q = q.filter(Notification.is_read.is_(False))
    if unresolved_only:
        q = q.filter(Notification.is_resolved.is_(False))
    return [_out(n) for n in q.order_by(Notification.created_at.desc()).limit(100).all()]


@router.post("/refresh", response_model=RefreshReport)
def refresh(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    created = refresh_alerts(db, current_user)
    total = db.query(Notification).filter(Notification.user_id == current_user.id).count()
    return RefreshReport(new_alerts=created, total_alerts=total)


@router.post("/{notification_id}/read", status_code=204)
def mark_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    n = _get_notification(db, current_user, notification_id)
    n.is_read = True
    db.commit()


@router.post("/{notification_id}/resolve", response_model=NotificationOut)
def resolve_alert(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark an alert resolved once the user has acted on it."""
    n = _get_notification(db, current_user, notification_id)
    n.is_resolved = True
    n.resolved_at = datetime.utcnow()
    n.is_read = True
    db.commit()
    db.refresh(n)
    return _out(n)


@router.post("/read-all", status_code=204)
def mark_all_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read.is_(False)
    ).update({"is_read": True})
    db.commit()


def _get_notification(db: Session, user: User, notification_id: int) -> Notification:
    n = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == user.id)
        .first()
    )
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    return n
