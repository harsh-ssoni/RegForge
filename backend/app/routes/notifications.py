"""Mobile device registration and the user's notification feed."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.user_notification import UserNotification
from app.notifications import fcm_client
from app.notifications.service import documentation_route, register_device, unregister_device
from app.services.service_session import get_current_user
from app.supabase_db.session import get_db

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


class DeviceRegistration(BaseModel):
    fcm_token: str = Field(min_length=20, max_length=512)
    platform: Literal["android", "ios"]
    app_version: str | None = Field(default=None, max_length=40)


class DeviceUnregistration(BaseModel):
    fcm_token: str = Field(min_length=20, max_length=512)


class NotificationItem(BaseModel):
    id: int
    type: str
    title: str
    body: str
    project_id: int | None
    documentation_id: int | None
    version_id: int | None
    repository_name: str | None
    route: str
    is_read: bool
    created_at: datetime


class NotificationListResponse(BaseModel):
    notifications: list[NotificationItem]
    unread_count: int
    push_enabled: bool


def _to_item(n: UserNotification) -> NotificationItem:
    route = (
        documentation_route(n.project_id, n.version_id)
        if n.project_id and n.version_id
        else "/notifications"
    )
    return NotificationItem(
        id=n.id,
        type=n.type,
        title=n.title,
        body=n.body,
        project_id=n.project_id,
        documentation_id=n.documentation_id,
        version_id=n.version_id,
        repository_name=n.repository_name,
        route=route,
        is_read=n.read_at is not None,
        created_at=n.created_at,
    )


@router.post("/devices", status_code=201)
def register(payload: DeviceRegistration, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(db, request)
    device = register_device(
        db,
        user_id=user.id,
        fcm_token=payload.fcm_token,
        platform=payload.platform,
        app_version=payload.app_version,
    )
    return {"id": device.id, "registered": True, "push_enabled": fcm_client.is_configured()}


@router.post("/devices/unregister")
def unregister(payload: DeviceUnregistration, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(db, request)
    return {"unregistered": unregister_device(db, user_id=user.id, fcm_token=payload.fcm_token)}


@router.get("", response_model=NotificationListResponse)
def list_notifications(request: Request, limit: int = 50, db: Session = Depends(get_db)):
    user = get_current_user(db, request)
    limit = max(1, min(limit, 100))
    rows = (
        db.query(UserNotification)
        .filter(UserNotification.user_id == user.id)
        .order_by(UserNotification.created_at.desc(), UserNotification.id.desc())
        .limit(limit)
        .all()
    )
    unread = (
        db.query(UserNotification)
        .filter(UserNotification.user_id == user.id, UserNotification.read_at.is_(None))
        .count()
    )
    return NotificationListResponse(
        notifications=[_to_item(n) for n in rows],
        unread_count=unread,
        push_enabled=fcm_client.is_configured(),
    )


@router.post("/{notification_id}/read", response_model=NotificationItem)
def mark_read(notification_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(db, request)
    n = (
        db.query(UserNotification)
        .filter(UserNotification.id == notification_id, UserNotification.user_id == user.id)
        .first()
    )
    if n is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if n.read_at is None:
        n.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(n)
    return _to_item(n)


@router.post("/read-all")
def mark_all_read(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(db, request)
    updated = (
        db.query(UserNotification)
        .filter(UserNotification.user_id == user.id, UserNotification.read_at.is_(None))
        .update({UserNotification.read_at: datetime.now(timezone.utc)}, synchronize_session=False)
    )
    db.commit()
    return {"updated": updated}
