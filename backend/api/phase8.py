"""Phase 8 observability + backend-platform status (owner-scoped).

No admin role exists in AEGIS yet, so metrics are strictly the
caller's own counts — never cross-user aggregates.
"""
from fastapi import APIRouter
from sqlalchemy import func, select

from api.deps import SessionDep, CurrentUserDep
from core.backend_provider import backend_platform_status
from core.config import settings
from db.models import (AgentTask, ApprovalRequest, Conversation, Memory,
                       Notification, Project)
from providers import get_gateway

router = APIRouter(tags=["observability"])


def _count(session, model, user_id, *extra):
    return session.execute(select(func.count(model.id)).where(
        model.user_id == user_id, *extra)).scalar_one()


@router.get("/metrics")
def metrics(session: SessionDep, current_user: CurrentUserDep):
    uid = current_user.id
    by_status = dict(session.execute(
        select(AgentTask.status, func.count(AgentTask.id))
        .where(AgentTask.user_id == uid)
        .group_by(AgentTask.status)).all())
    return {
        "version": settings.app_version,
        "scope": "owner",
        "tasks": {"total": sum(by_status.values()), "by_status": by_status},
        "approvals_pending": _count(session, ApprovalRequest, uid,
                                     ApprovalRequest.status == "pending"),
        "conversations": _count(session, Conversation, uid),
        "memories": _count(session, Memory, uid),
        "projects": _count(session, Project, uid),
        "notifications_unread": _count(session, Notification, uid,
                                       Notification.read_at.is_(None)),
        "execution_halted": bool(getattr(current_user, "execution_halted", False)),
        "providers": [{"provider": s.provider, "model": s.model,
                       "status": s.status, "configured": s.configured,
                       "health": s.health}
                      for s in get_gateway().statuses()],
        "backend_platform": backend_platform_status(),
        "tracing": "planned (OpenTelemetry not added; request-id + "
                   "structured redacted logs are live)",
    }


@router.get("/backend-platform")
def backend_platform(current_user: CurrentUserDep):
    return backend_platform_status()
