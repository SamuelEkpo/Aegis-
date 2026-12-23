"""Agent task API (Phase 3 runtime): plan -> run -> approval pause/resume
-> verify. Owner-scoped throughout."""
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select
from typing import List
from db.models import AgentTask, TaskStep
from api.schemas import AgentTaskCreate, AgentTaskCreateResponse, AgentTaskPublic
from api.deps import SessionDep, CurrentUserDep
from api.tools import TOOLS
from core.agent_runtime import run_task, validate_plan
router = APIRouter(tags=["agent"])

def _pub(t):
    return {"id": str(t.id), "user_id": str(t.user_id), "title": t.title,
            "description": t.description, "status": t.status,
            "risk_level": t.risk_level, "created_at": t.created_at,
            "started_at": t.started_at, "completed_at": t.completed_at,
            "plan": t.plan, "acceptance_criteria": t.acceptance_criteria,
            "checkpoint": t.checkpoint, "result": t.result, "error": t.error}

def _get(session, user, task_id):
    t = session.execute(select(AgentTask).where(
        AgentTask.id == task_id, AgentTask.user_id == user.id)).scalar_one_or_none()
    if not t:
        raise HTTPException(404, "Task not found")
    return t

@router.post("/tasks", response_model=AgentTaskCreateResponse)
def create_task(task_in: AgentTaskCreate, session: SessionDep, current_user: CurrentUserDep):
    steps = validate_plan([s.model_dump() for s in task_in.steps], TOOLS, task_in.max_steps) \
        if task_in.steps else []
    risk = max([TOOLS[s["tool_name"]] for s in steps], default=task_in.risk_level or 0)
    t = AgentTask(user_id=current_user.id, title=task_in.title,
                  description=task_in.description, risk_level=risk, status="pending",
                  plan={"alternatives": task_in.alternatives,
                        "selected_approach": task_in.selected_approach},
                  acceptance_criteria=task_in.acceptance_criteria or None,
                  max_steps=task_in.max_steps, deadline_seconds=task_in.deadline_seconds)
    session.add(t); session.commit(); session.refresh(t)
    for s in steps:
        session.add(TaskStep(task_id=t.id, step_number=s["step_number"],
                             tool_name=s["tool_name"], input_data=s["input_data"],
                             depends_on=s["depends_on"], max_attempts=s["max_attempts"],
                             idempotency_key=f"{t.id}:{s['step_number']}", status="pending"))
    session.commit()
    return _pub(t)

@router.get("/tasks", response_model=List[AgentTaskCreateResponse])
@router.get("/tasks/", response_model=List[AgentTaskCreateResponse], include_in_schema=False)
def list_tasks(session: SessionDep, current_user: CurrentUserDep,
               limit: int = Query(50, ge=1, le=200),
               offset: int = Query(0, ge=0, le=100000)):
    return [_pub(t) for t in session.execute(select(AgentTask).where(
        AgentTask.user_id == current_user.id)
        .order_by(AgentTask.created_at.desc()).limit(limit).offset(offset)).scalars().all()]

@router.get("/tasks/{task_id}", response_model=AgentTaskPublic)
def get_task(task_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep):
    t = _get(session, current_user, task_id)
    steps = session.execute(select(TaskStep).where(TaskStep.task_id == t.id)
                            .order_by(TaskStep.step_number)).scalars().all()
    d = _pub(t)
    d["steps"] = [{"id": str(s.id), "task_id": str(s.task_id),
                   "step_number": s.step_number, "tool_name": s.tool_name,
                   "input_data": s.input_data, "output_data": s.output_data,
                   "status": s.status, "created_at": s.created_at,
                   "completed_at": s.completed_at} for s in steps]
    return d

@router.post("/tasks/{task_id}/run", response_model=AgentTaskCreateResponse)
def run(task_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep):
    t = _get(session, current_user, task_id)
    if t.status == "paused":
        raise HTTPException(409, "Task is paused; resume it first")
    return _pub(run_task(session, current_user, t))

@router.post("/tasks/{task_id}/pause", response_model=AgentTaskCreateResponse)
def pause(task_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep):
    t = _get(session, current_user, task_id)
    if t.status in ("completed", "failed", "cancelled"):
        raise HTTPException(409, f"Task is {t.status}")
    t.status = "paused"; session.add(t); session.commit(); return _pub(t)

@router.post("/tasks/{task_id}/resume", response_model=AgentTaskCreateResponse)
def resume(task_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep):
    t = _get(session, current_user, task_id)
    if t.status != "paused":
        raise HTTPException(409, "Task is not paused")
    t.status = "pending"; session.add(t); session.commit()
    return _pub(run_task(session, current_user, t))

@router.post("/tasks/{task_id}/cancel", status_code=204)
def cancel_task(task_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep):
    t = _get(session, current_user, task_id)
    if t.status in ("completed", "failed"):
        raise HTTPException(409, f"Task is {t.status}")
    t.status = "cancelled"; t.completed_at = datetime.now(timezone.utc)
    session.add(t); session.commit()
