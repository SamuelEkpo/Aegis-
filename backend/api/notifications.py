"""Phase 6 notification inbox API. Owner-scoped; cross-user = 404.
In-app only: no push/FCM/email delivery is claimed in Phase 6."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from api.deps import CurrentUserDep, SessionDep
from api.schemas import NotificationCreate
from core.memory import contains_secret
from core.notifications import create_notification
from db.models import Device, Notification

router = APIRouter(tags=["notifications"])


def _pub(n):
    return {"id": str(n.id),
            "device_id": str(n.device_id) if n.device_id else None,
            "kind": n.kind, "title": n.title, "body": n.body,
            "ref_type": n.ref_type,
            "ref_id": str(n.ref_id) if n.ref_id else None,
            "read": n.read_at is not None,
            "read_at": n.read_at, "created_at": n.created_at}


@router.get("")
@router.get("/", include_in_schema=False)
def list_notifications(session: SessionDep, current_user: CurrentUserDep,
                       unread_only: bool = False,
                       device_id: str | None = None,
                       limit: int = Query(50, ge=1, le=200)):
    q = select(Notification).where(Notification.user_id == current_user.id)
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    if device_id:
        try:
            did = uuid.UUID(device_id)
        except Exception:
            raise HTTPException(422, "Invalid device_id")
        q = q.where(Notification.device_id == did)
    rows = session.execute(q.order_by(Notification.created_at.desc())
                           .limit(limit)).scalars().all()
    unread = session.execute(select(Notification).where(
        Notification.user_id == current_user.id,
        Notification.read_at.is_(None))).scalars().all()
    return {"notifications": [_pub(n) for n in rows],
            "unread_count": len(unread)}


@router.post("", status_code=201)
def create(body: NotificationCreate, session: SessionDep,
           current_user: CurrentUserDep):
    if contains_secret(body.title) or contains_secret(body.body or ""):
        raise HTTPException(422, "Notification looks like it contains a "
                                 "secret; refusing to store it")
    device_id = None
    if body.device_id:
        try:
            did = uuid.UUID(body.device_id)
        except Exception:
            raise HTTPException(422, "Invalid device_id")
        d = session.execute(select(Device).where(
            Device.id == did,
            Device.user_id == current_user.id)).scalar_one_or_none()
        if d is None:
            raise HTTPException(404, "Device not found")
        device_id = d.id
    n = create_notification(session, current_user.id, body.kind, body.title,
                            body.body, device_id=device_id)
    return _pub(n)


@router.post("/read-all")
def read_all(session: SessionDep, current_user: CurrentUserDep):
    rows = session.execute(select(Notification).where(
        Notification.user_id == current_user.id,
        Notification.read_at.is_(None))).scalars().all()
    now = datetime.now(timezone.utc)
    for n in rows:
        n.read_at = now; session.add(n)
    session.commit()
    return {"marked_read": len(rows)}


@router.post("/{notification_id}/read")
def mark_read(notification_id: uuid.UUID, session: SessionDep,
              current_user: CurrentUserDep):
    n = session.execute(select(Notification).where(
        Notification.id == notification_id,
        Notification.user_id == current_user.id)).scalar_one_or_none()
    if n is None:
        raise HTTPException(404, "Notification not found")
    if n.read_at is None:
        n.read_at = datetime.now(timezone.utc)
        session.add(n); session.commit(); session.refresh(n)
    return _pub(n)


@router.delete("/{notification_id}", status_code=204)
def delete_notification(notification_id: uuid.UUID, session: SessionDep,
                        current_user: CurrentUserDep):
    n = session.execute(select(Notification).where(
        Notification.id == notification_id,
        Notification.user_id == current_user.id)).scalar_one_or_none()
    if n is None:
        raise HTTPException(404, "Notification not found")
    session.delete(n); session.commit()
