import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from typing import List
from db.models import AgentTask, TaskStep
from api.schemas import AgentTaskCreate, AgentTaskCreateResponse, AgentTaskPublic
from api.deps import SessionDep, CurrentUserDep
router=APIRouter(tags=["agent"])
def _pub(t): return {"id":str(t.id),"user_id":str(t.user_id),"title":t.title,"description":t.description,"status":t.status,"risk_level":t.risk_level,"created_at":t.created_at,"started_at":t.started_at,"completed_at":t.completed_at}
@router.post("/tasks", response_model=AgentTaskCreateResponse)
def create_task(task_in: AgentTaskCreate, session: SessionDep, current_user: CurrentUserDep):
    t=AgentTask(user_id=current_user.id,title=task_in.title,description=task_in.description,risk_level=task_in.risk_level or 0,status="pending")
    session.add(t); session.commit(); session.refresh(t); return _pub(t)
@router.get("/tasks", response_model=List[AgentTaskCreateResponse])
@router.get("/tasks/", response_model=List[AgentTaskCreateResponse], include_in_schema=False)
def list_tasks(session: SessionDep, current_user: CurrentUserDep):
    return [_pub(t) for t in session.execute(select(AgentTask).where(AgentTask.user_id==current_user.id)).scalars().all()]
@router.get("/tasks/{task_id}", response_model=AgentTaskPublic)
def get_task(task_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep):
    t=session.execute(select(AgentTask).where(AgentTask.id==task_id,AgentTask.user_id==current_user.id)).scalar_one_or_none()
    if not t: raise HTTPException(404,"Task not found")
    steps=session.execute(select(TaskStep).where(TaskStep.task_id==t.id).order_by(TaskStep.step_number)).scalars().all()
    d=_pub(t); d["steps"]=[{"id":str(s.id),"task_id":str(s.task_id),"step_number":s.step_number,"tool_name":s.tool_name,"input_data":s.input_data,"output_data":s.output_data,"status":s.status,"created_at":s.created_at,"completed_at":s.completed_at} for s in steps]; return d
@router.post("/tasks/{task_id}/cancel", status_code=204)
def cancel_task(task_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep):
    t=session.execute(select(AgentTask).where(AgentTask.id==task_id,AgentTask.user_id==current_user.id)).scalar_one_or_none()
    if not t: raise HTTPException(404,"Task not found")
    t.status="cancelled"; t.completed_at=datetime.now(timezone.utc); session.add(t); session.commit()
