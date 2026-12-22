# Agent router — task submission and status
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from db import get_session
from db.models import User, AgentTask, TaskStep
from api.schemas import (
    AgentTaskCreate,
    AgentTaskCreateResponse,
    AgentTaskPublic,
    AgentTaskUpdate,
    TaskStepPublic,
    TaskStepCreate,
)


router = APIRouter(prefix="/api/v1/agent", tags=["agent"])


@router.post("/tasks")
def create_task(
    task_in: AgentTaskCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
):
    """Submit a new agent task."""
    task = AgentTask(
        user_id=current_user.id,
        title=task_in.title,
        description=task_in.description,
        risk_level=task_in.risk_level or 0,
        status="pending",
    )
    session.add(task)
    session.commit()
    session.refresh(task)

    return {
        "id": task.id,
        "user_id": task.user_id,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "risk_level": task.risk_level,
        "created_at": task.created_at,
        "started_at": task.started_at,
        "completed_at": task.completed_at,
    }


@router.get("/tasks/{task_id}")
def get_task(
    task_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
):
    """Get task status — user-scoped, cross-user access denied."""
    stmt = select(AgentTask).where(
        AgentTask.id == task_id, AgentTask.user_id == current_user.id
    )
    task = session.execute(stmt).scalar_one_or_none()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found",
        )

    # Load steps
    steps_stmt = select(TaskStep).where(TaskStep.task_id == task.id).order_by(TaskStep.step_number)
    steps = session.execute(steps_stmt).scalars().all()

    return {
        "id": task.id,
        "user_id": task.user_id,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "risk_level": task.risk_level,
        "created_at": task.created_at,
        "started_at": task.started_at,
        "completed_at": task.completed_at,
        "steps": [
            {
                "id": s.id,
                "task_id": s.task_id,
                "step_number": s.step_number,
                "tool_name": s.tool_name,
                "input_data": s.input_data,
                "output_data": s.output_data,
                "status": s.status,
                "created_at": s.created_at,
                "completed_at": s.completed_at,
            }
            for s in steps
        ],
    }


@router.post("/tasks/{task_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
def cancel_task(
    task_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
):
    """Cancel a task — user-scoped only."""
    stmt = select(AgentTask).where(
        AgentTask.id == task_id, AgentTask.user_id == current_user.id
    )
    task = session.execute(stmt).scalar_one_or_none()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found",
        )

    task.status = "cancelled"
    task.completed_at = datetime.now(timezone.utc) if hasattr(task, 'completed_at') else None
    session.add(task)
    session.commit()