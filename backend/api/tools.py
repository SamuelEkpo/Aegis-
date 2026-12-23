"""Allowlisted device tools with approval policy. Server never runs shell/arbitrary FS.
File tools are confined to AEGIS_AUTHORIZED_ROOT (default ./authorized_files).
open_application returns a queued device action - honest: server cannot open phone apps."""
import hashlib, json, os, platform, shutil, time, uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from core.config import settings
from sqlalchemy import select, update
from db.models import AuditEvent, AgentTask, ApprovalRequest
from core.policy import decide_tool
from core.audit import record_audit
from core.notifications import create_notification
from api.deps import SessionDep, CurrentUserDep
router=APIRouter(tags=["tools"])
# risk 0-5; >=3 requires a server-side ApprovalRequest (bound user/tool/args,
# expiring, single-use) approved via /approvals/{id}/approve. No client flag.
TOOLS={
 "get_system_status":0,"get_device_information":0,"list_authorized_files":1,
 "search_authorized_files":1,"read_project_metadata":1,"create_reminder":2,
 "create_text_document":3,"open_application":4}
ALLOWED_APPS={"settings","camera","files","browser","calendar","clock","messages","phone"}
class ToolRequest(BaseModel):
    tool:str; arguments:dict=Field(default_factory=dict)  # no client-side approval flag
def _base_root():
    r=Path(settings.authorized_root or os.environ.get("AEGIS_AUTHORIZED_ROOT") or "authorized_files").expanduser().resolve()
    r.mkdir(parents=True,exist_ok=True); return r
def _root(user):
    # Per-user namespace: users can never list/read/write each other's files.
    r=(_base_root()/str(user.id)).resolve(); r.mkdir(parents=True,exist_ok=True); return r
def _safe(user,rel:str):
    root=_root(user); p=(root/rel).resolve()
    if root!=p and root not in p.parents: raise HTTPException(403,"Path outside authorized root")
    return p
def _audit(session,user,tool,result):
    record_audit(session,user.id,"tool_execution",tool,result,{"tool":tool})
@router.get("")
def list_tools(current_user:CurrentUserDep):
    return {"tools":[{"name":k,"risk_level":v,"approval_required":v>=3} for k,v in TOOLS.items()]}
def _args_hash(args): return hashlib.sha256(json.dumps(args,sort_keys=True,default=str).encode()).hexdigest()
def _run_tool(tool,a,session,current_user):
    risk=TOOLS[tool]
    class _R: pass
    req=_R(); req.tool=tool
    try:
        if req.tool=="get_system_status":
            out={"status":"operational","uptime_hint":int(time.time()),"disk_free_mb":shutil.disk_usage(_root(current_user)).free//1048576}
        elif req.tool=="get_device_information":
            out={"platform":platform.system(),"release":platform.release(),"machine":platform.machine(),"python":platform.python_version()}
        elif req.tool=="list_authorized_files":
            base=_safe(current_user,str(a.get("path","."))); out={"files":sorted(str(p.relative_to(_root(current_user))) for p in base.rglob("*") if p.is_file())[:200]}
        elif req.tool=="search_authorized_files":
            q=str(a.get("query","")).lower()
            if not q: raise HTTPException(422,"query required")
            out={"matches":[str(p.relative_to(_root(current_user))) for p in _root(current_user).rglob("*") if p.is_file() and q in p.name.lower()][:200]}
        elif req.tool=="read_project_metadata":
            base=_safe(current_user,str(a.get("path",".")))
            out={"path":str(base.relative_to(_root(current_user))) if base!=_root(current_user) else ".","exists":base.exists(),
                 "files":[p.name for p in base.iterdir()][:100] if base.is_dir() else []}
        elif req.tool=="create_reminder":
            title=str(a.get("title","")).strip()
            if not title: raise HTTPException(422,"title required")
            t=AgentTask(user_id=current_user.id,title=f"Reminder: {title}",description=str(a.get("when","")),status="pending",risk_level=2)
            session.add(t); session.commit(); session.refresh(t); out={"reminder_id":str(t.id),"title":title,"when":a.get("when")}
        elif req.tool=="create_text_document":
            name=str(a.get("filename","")); content=str(a.get("content",""))
            if Path(name).suffix.lower() not in {".txt",".md"}: raise HTTPException(422,"Only .txt/.md")
            if len(content)>100_000: raise HTTPException(422,"Content too large")
            p=_safe(current_user,name)
            if p.exists(): raise HTTPException(409,"File exists, not overwriting")
            p.parent.mkdir(parents=True,exist_ok=True); p.write_text(content); out={"created":str(p.relative_to(_root(current_user)))}
        elif req.tool=="open_application":
            app=str(a.get("application","")).lower()
            if app not in ALLOWED_APPS: raise HTTPException(403,"Application not allowlisted")
            out={"device_action":"open_application","application":app,"executed":False,
                 "note":"Queued for device; server cannot open phone apps. Android client must execute after approval."}
            _audit(session,current_user,req.tool,"queued")
            return {"status":"queued_for_device","tool":req.tool,"risk_level":risk,"result":out}
    except HTTPException:
        _audit(session,current_user,req.tool,"blocked"); raise
    _audit(session,current_user,req.tool,"success")
    return {"status":"completed","tool":req.tool,"risk_level":risk,"result":out}


@router.post("/execute")
def execute(req:ToolRequest,session:SessionDep,current_user:CurrentUserDep):
    if req.tool not in TOOLS: raise HTTPException(403,"Tool not allowlisted")
    risk=TOOLS[req.tool]
    decision=decide_tool(req.tool,risk,execution_halted=bool(getattr(current_user,"execution_halted",False)))
    if decision.outcome in ("halted","blocked"):
        _audit(session,current_user,req.tool,decision.outcome)
        raise HTTPException(423 if decision.outcome=="halted" else 403,decision.reason)
    if decision.outcome=="approval_required":
        rec=ApprovalRequest(user_id=current_user.id,session_id=getattr(current_user,"_session_id",None),tool=req.tool,arguments=req.arguments,
            arguments_hash=_args_hash(req.arguments),risk_level=risk,status="pending",
            expires_at=datetime.now(timezone.utc)+timedelta(minutes=settings.approval_ttl_minutes))
        session.add(rec); session.commit(); session.refresh(rec)
        _audit(session,current_user,req.tool,"approval_required")
        create_notification(session,current_user.id,"approval_needed",
            f"Approval needed: {req.tool}",
            "A high-risk tool request is waiting for your approval.",
            ref_type="approval",ref_id=rec.id,
            dedupe_key=f"approval-needed:{rec.id}")
        return {"status":"approval_required","tool":req.tool,"risk_level":risk,"executed":False,
                "approval_id":str(rec.id),"expires_at":rec.expires_at.isoformat()}
    return _run_tool(req.tool,req.arguments,session,current_user)

def _get_approval(session,user,approval_id):
    try: aid=uuid.UUID(str(approval_id))
    except ValueError: raise HTTPException(404,"Approval not found")
    rec=session.execute(select(ApprovalRequest).where(
        ApprovalRequest.id==aid,ApprovalRequest.user_id==user.id)).scalar_one_or_none()
    if rec is None: raise HTTPException(404,"Approval not found")
    exp=rec.expires_at
    if exp.tzinfo is None: exp=exp.replace(tzinfo=timezone.utc)
    if rec.status=="pending" and exp<=datetime.now(timezone.utc):
        rec.status="expired"; session.add(rec); session.commit()
    return rec

@router.get("/approvals")
def list_approvals(session:SessionDep,current_user:CurrentUserDep,
                   limit:int=Query(50,ge=1,le=200),offset:int=Query(0,ge=0,le=100000)):
    rows=session.execute(select(ApprovalRequest).where(
        ApprovalRequest.user_id==current_user.id,ApprovalRequest.status=="pending")
        .order_by(ApprovalRequest.created_at.desc()).limit(limit).offset(offset)).scalars().all()
    return {"approvals":[{"approval_id":str(r.id),"tool":r.tool,"arguments":r.arguments,
        "risk_level":r.risk_level,"status":r.status,"expires_at":r.expires_at.isoformat()} for r in rows]}

@router.post("/approvals/{approval_id}/approve")
def approve(approval_id:str,session:SessionDep,current_user:CurrentUserDep):
    rec=_get_approval(session,current_user,approval_id)
    if rec.status!="pending": raise HTTPException(409,f"Approval is {rec.status}")
    if _args_hash(rec.arguments)!=rec.arguments_hash: raise HTTPException(409,"Approval arguments tampered")
    if getattr(current_user,"execution_halted",False):
        raise HTTPException(423,"Emergency stop is active for this account")
    # Atomic claim: only one concurrent approve can win pending->executed.
    claimed=session.execute(update(ApprovalRequest).where(
        ApprovalRequest.id==rec.id,ApprovalRequest.status=="pending")
        .values(status="executed",decided_at=datetime.now(timezone.utc)))
    session.commit()
    if claimed.rowcount!=1: raise HTTPException(409,"Approval already decided")
    _audit(session,current_user,rec.tool,"approved")
    out=_run_tool(rec.tool,dict(rec.arguments),session,current_user)
    rec.result=out; session.add(rec); session.commit()  # runtime resumes from this, never re-executes
    return out

@router.post("/approvals/{approval_id}/deny")
def deny(approval_id:str,session:SessionDep,current_user:CurrentUserDep):
    rec=_get_approval(session,current_user,approval_id)
    if rec.status!="pending": raise HTTPException(409,f"Approval is {rec.status}")
    rec.status="denied"; rec.decided_at=datetime.now(timezone.utc); session.add(rec); session.commit()
    _audit(session,current_user,rec.tool,"denied")
    return {"status":"denied","approval_id":str(rec.id),"executed":False}


@router.post("/emergency-stop")
def emergency_stop(session:SessionDep,current_user:CurrentUserDep):
    """Halt all tool execution for this account until resumed."""
    current_user.execution_halted=True; session.add(current_user)
    record_audit(session,current_user.id,"governance","emergency_stop","success",{},commit=False)
    session.commit()
    return {"execution_halted":True}

@router.post("/emergency-stop/resume")
def emergency_resume(session:SessionDep,current_user:CurrentUserDep):
    current_user.execution_halted=False; session.add(current_user)
    record_audit(session,current_user.id,"governance","emergency_stop_resumed","success",{},commit=False)
    session.commit()
    return {"execution_halted":False}

@router.get("/emergency-stop")
def emergency_status(current_user:CurrentUserDep):
    return {"execution_halted":bool(getattr(current_user,"execution_halted",False))}
