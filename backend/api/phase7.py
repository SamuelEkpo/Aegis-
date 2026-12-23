"""Phase 7 API: specialist agents + coordination, MCP surface, A2A card/
inbox (partial), Sentinel dashboard/threat model, Simulation Lab,
proactive checks. Owner-scoped throughout (cross-user = 404).

Honest bounds: assignment/coordination is deterministic rule-based
orchestration recording; tool execution still goes through Phase 1
policy/approval (directly, via MCP call, or via the Phase 3 runtime).
No external MCP/A2A federation is claimed: external servers are a
registry with guarded explicit health checks, and A2A approval accepts
a record without executing anything.
"""
import hashlib
import json
import re
import shutil
import time
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from api.deps import CurrentUserDep, SessionDep
from api.engineering import _get as _get_project, _project_dir
from api.engineering import scan as engineering_scan
from api.schemas import ScanRequest
from api.tools import TOOLS, ToolRequest, _root
from api.tools import execute as tools_execute
from core.audit import record_audit
from core.engineering import impact_analysis, scan_project
from core.memory import contains_secret
from core.notifications import create_notification
from core.phase7 import (MAX_DELEGATIONS, PROACTIVE_CHECKS, SCAN_PROFILES,
                         SPECIALISTS, assign_steps, check_scope,
                         mcp_manifest, pick_verifier, resolved_ips_are_public,
                         specialist_view, threat_model, validate_external_url)
from core.policy import decide_tool
from db.models import (A2aDelegationRequest, AgentRun, AgentTask,
                       ApprovalRequest, DelegationRecord, McpServer,
                       Notification, ProactiveCheckConfig, Project,
                       SentinelFinding, SimulationRun, SpecialistConfig,
                       TaskStep)

agents_router = APIRouter(tags=["agents"])
mcp_router = APIRouter(tags=["mcp"])
a2a_router = APIRouter(tags=["a2a"])
sentinel_router = APIRouter(tags=["sentinel"])
simulation_router = APIRouter(tags=["simulation"])
proactive_router = APIRouter(tags=["proactive"])


def _now():
    return datetime.now(timezone.utc)


def _aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt


def _configs(session, user):
    return {c.agent_key: c for c in session.execute(select(SpecialistConfig)
            .where(SpecialistConfig.user_id == user.id)).scalars().all()}


def _enabled(session, user):
    cfg = _configs(session, user)
    return {k for k in SPECIALISTS
            if cfg.get(k) is None or cfg[k].enabled}, cfg


def _check_halted(user):
    if getattr(user, "execution_halted", False):
        raise HTTPException(423, "Emergency stop is active for this account")


# --- Specialist registry -------------------------------------------------
@agents_router.get("")
def list_specialists(session: SessionDep, current_user: CurrentUserDep):
    cfg = _configs(session, current_user)
    return {"specialists": [specialist_view(k, cfg.get(k)) for k in SPECIALISTS],
            "orchestration": "deterministic_rule_based",
            "note": "Assignment is keyword/scope rules, labelled as such. "
                    "Model proposals enter only via the Phase 2 gateway; "
                    "policy authorises every tool call."}


class SpecialistUpdate(BaseModel):
    enabled: bool | None = None
    budget_steps: int | None = Field(None, ge=1, le=50)


@agents_router.patch("/{agent_key}")
def update_specialist(agent_key: str, body: SpecialistUpdate,
                      session: SessionDep, current_user: CurrentUserDep):
    if agent_key not in SPECIALISTS:
        raise HTTPException(404, "Specialist not found")
    cfg = _configs(session, current_user).get(agent_key)
    if cfg is None:
        cfg = SpecialistConfig(user_id=current_user.id, agent_key=agent_key)
    if body.enabled is not None:
        cfg.enabled = body.enabled
    if body.budget_steps is not None:
        # Owner may shrink, never exceed, the defined budget.
        cfg.budget_steps = min(body.budget_steps,
                               SPECIALISTS[agent_key]["budget"]["max_steps"])
    session.add(cfg); session.commit(); session.refresh(cfg)
    return specialist_view(agent_key, cfg)


class AssignRequest(BaseModel):
    steps: list[dict] = Field(..., min_length=1, max_length=50)


@agents_router.post("/assign")
def assign(body: AssignRequest, session: SessionDep,
           current_user: CurrentUserDep):
    enabled, _ = _enabled(session, current_user)
    assignments, conflicts = assign_steps(body.steps, enabled)
    return {"assignments": assignments, "conflicts": conflicts,
            "method": "deterministic_keyword_and_scope_rules"}


class ToolCheck(BaseModel):
    tool: str
    arguments: dict = Field(default_factory=dict)


@agents_router.post("/{agent_key}/tool-check")
def tool_check(agent_key: str, body: ToolCheck, session: SessionDep,
               current_user: CurrentUserDep):
    enabled, _ = _enabled(session, current_user)
    if agent_key not in SPECIALISTS:
        raise HTTPException(404, "Specialist not found")
    if agent_key not in enabled:
        return {"allowed": False, "reason": f"{agent_key} is disabled by owner"}
    ok, reason = check_scope(agent_key, body.tool)
    if not ok:
        return {"allowed": False, "reason": reason}
    decision = decide_tool(body.tool, TOOLS[body.tool],
                           execution_halted=bool(current_user.execution_halted))
    return {"allowed": decision.allowed, "outcome": decision.outcome,
            "reason": decision.reason, "risk_level": TOOLS[body.tool]}


@agents_router.post("/{agent_key}/execute")
def specialist_execute(agent_key: str, body: ToolCheck, session: SessionDep,
                       current_user: CurrentUserDep):
    """Specialist tool call: scope first, then the exact Phase 1
    policy/approval path. Scope can never bypass approval."""
    enabled, _ = _enabled(session, current_user)
    if agent_key not in SPECIALISTS:
        raise HTTPException(404, "Specialist not found")
    if agent_key not in enabled:
        raise HTTPException(403, f"{agent_key} is disabled by owner")
    ok, reason = check_scope(agent_key, body.tool)
    if not ok:
        record_audit(session, current_user.id, "specialist",
                     f"{agent_key}:{body.tool}", "blocked", {"reason": reason})
        raise HTTPException(403, reason)
    return tools_execute(ToolRequest(tool=body.tool, arguments=body.arguments),
                         session, current_user)


def _get_task(session, user, task_id):
    t = session.execute(select(AgentTask).where(
        AgentTask.id == task_id, AgentTask.user_id == user.id)).scalar_one_or_none()
    if t is None:
        raise HTTPException(404, "Task not found")
    return t


def _task_steps(session, task):
    return session.execute(select(TaskStep).where(TaskStep.task_id == task.id)
                           .order_by(TaskStep.step_number)).scalars().all()


def _run_pub(r):
    return {"id": str(r.id), "task_id": str(r.task_id) if r.task_id else None,
            "agent_key": r.agent_key, "role": r.role, "status": r.status,
            "steps_used": r.steps_used, "budget_steps": r.budget_steps,
            "elapsed_ms": r.elapsed_ms, "summary": r.summary,
            "created_at": r.created_at, "completed_at": r.completed_at}


@agents_router.get("/runs")
def list_runs(session: SessionDep, current_user: CurrentUserDep):
    rows = session.execute(select(AgentRun).where(
        AgentRun.user_id == current_user.id)
        .order_by(AgentRun.created_at.desc()).limit(100)).scalars().all()
    return {"runs": [_run_pub(r) for r in rows]}


@agents_router.get("/profiler")
def profiler(session: SessionDep, current_user: CurrentUserDep):
    """Profiler-lite from real agent-run records (steps/elapsed). No
    CPU/memory trace is claimed."""
    rows = session.execute(select(AgentRun).where(
        AgentRun.user_id == current_user.id)).scalars().all()
    by_agent = {}
    for r in rows:
        a = by_agent.setdefault(r.agent_key, {"runs": 0, "steps_used": 0,
                                              "elapsed_ms": 0})
        a["runs"] += 1; a["steps_used"] += r.steps_used
        a["elapsed_ms"] += r.elapsed_ms
    return {"by_agent": by_agent, "total_runs": len(rows),
            "note": "Aggregated from recorded agent runs only; no CPU/"
                    "memory/DB trace profiling is claimed."}


class CoordinateRequest(BaseModel):
    max_delegations: int = Field(10, ge=1, le=MAX_DELEGATIONS)


@agents_router.post("/tasks/{task_id}/coordinate")
def coordinate(task_id: uuid.UUID, body: CoordinateRequest,
               session: SessionDep, current_user: CurrentUserDep):
    """Sequential delegation chain over a Phase 3 task plan: assign,
    hand off step by step (bounded), detect conflicts, record runs and
    a reconciliation summary. Does not execute tools."""
    _check_halted(current_user)
    started = time.monotonic()
    task = _get_task(session, current_user, task_id)
    steps = _task_steps(session, task)
    if not steps:
        raise HTTPException(409, "Task has no planned steps to coordinate")
    if len(steps) > body.max_delegations:
        raise HTTPException(422, f"Plan has {len(steps)} steps, exceeding "
                                 f"max_delegations={body.max_delegations}; "
                                 "raise the cap (max 20) or split the task")
    enabled, cfg = _enabled(session, current_user)
    plan = [{"step_number": s.step_number, "tool_name": s.tool_name,
             "input_data": s.input_data or {}} for s in steps]
    assignments, conflicts = assign_steps(plan, enabled)
    unassigned = [a for a in assignments if not a["agent"]]
    chain_id = uuid.uuid4()
    delegations = []
    prev_agent = "orchestrator"
    for seq, a in enumerate(assignments, start=1):
        rec = DelegationRecord(
            user_id=current_user.id, task_id=task.id, chain_id=chain_id,
            sequence=seq, from_agent=prev_agent,
            to_agent=a["agent"] or "unassigned",
            step_number=a["step_number"], target=a.get("target"),
            status="blocked" if not a["agent"] else "handed_off",
            conflict=any(a["step_number"] in c["steps"] for c in conflicts),
            handoff={"tool_name": a["tool_name"], "reason": a["reason"],
                     "method": "deterministic_rules"})
        session.add(rec); delegations.append(rec)
        if a["agent"]:
            prev_agent = a["agent"]
    session.flush()
    executors = sorted({a["agent"] for a in assignments if a["agent"]})
    verifier = pick_verifier(set(executors), enabled)
    elapsed = int((time.monotonic() - started) * 1000)
    runs = []
    for key in executors:
        mine = [a for a in assignments if a["agent"] == key]
        budget = specialist_view(key, cfg.get(key))["budget"]["max_steps"]
        run = AgentRun(user_id=current_user.id, task_id=task.id, agent_key=key,
                       role="executor",
                       status="blocked" if len(mine) > budget else "assigned",
                       steps_used=len(mine), budget_steps=budget,
                       elapsed_ms=elapsed,
                       summary={"steps": [a["step_number"] for a in mine],
                                "over_budget": len(mine) > budget},
                       completed_at=_now())
        session.add(run); runs.append(run)
    over = [r.agent_key for r in runs if r.status == "blocked"]
    status = ("blocked_unassigned" if unassigned else
              "blocked_over_budget" if over else
              "conflicts_detected" if conflicts else "coordinated")
    reconciliation = {
        "status": status, "executors": executors, "verifier": verifier,
        "verifier_separation": bool(verifier and verifier not in executors),
        "conflicts": conflicts,
        "unassigned_steps": [a["step_number"] for a in unassigned],
        "over_budget_agents": over,
        "step_statuses": {str(s.step_number): s.status for s in steps},
        "note": "Coordination record only; execute via the Phase 3 task "
                "runtime, which enforces policy/approval per step."}
    session.commit()
    record_audit(session, current_user.id, "specialist",
                 f"coordinate task {task.id}", status,
                 {"chain_id": str(chain_id), "executors": executors})
    return {"chain_id": str(chain_id), "assignments": assignments,
            "delegations": [{"sequence": d.sequence, "from_agent": d.from_agent,
                             "to_agent": d.to_agent,
                             "step_number": d.step_number,
                             "target": d.target, "status": d.status,
                             "conflict": d.conflict} for d in delegations],
            "runs": [_run_pub(r) for r in runs],
            "reconciliation": reconciliation,
            "max_delegations": body.max_delegations}


class VerifyRequest(BaseModel):
    verifier_agent: str


@agents_router.post("/runs/{run_id}/verify")
def verify_run(run_id: uuid.UUID, body: VerifyRequest, session: SessionDep,
               current_user: CurrentUserDep):
    """Independent verification record: verifier != executor, enforced.
    Evidence is the linked task's real step statuses, not a summary."""
    run = session.execute(select(AgentRun).where(
        AgentRun.id == run_id, AgentRun.user_id == current_user.id)).scalar_one_or_none()
    if run is None:
        raise HTTPException(404, "Agent run not found")
    if body.verifier_agent == run.agent_key:
        raise HTTPException(422, "Verifier must be independent of the "
                                 "executor (verifier != executor)")
    enabled, cfg = _enabled(session, current_user)
    if body.verifier_agent not in SPECIALISTS or body.verifier_agent not in enabled:
        raise HTTPException(422, "Verifier specialist unknown or disabled")
    evidence = {"executor": run.agent_key, "verifier": body.verifier_agent}
    passed = None
    if run.task_id:
        steps = _task_steps(session, _get_task(session, current_user, run.task_id))
        evidence["step_statuses"] = {str(s.step_number): s.status for s in steps}
        mine = (run.summary or {}).get("steps") or []
        passed = all(any(s.step_number == n and s.status == "completed"
                         for s in steps) for n in mine) if mine else None
    vrun = AgentRun(user_id=current_user.id, task_id=run.task_id,
                    agent_key=body.verifier_agent, role="verifier",
                    status="verified" if passed else "verification_recorded",
                    steps_used=0,
                    budget_steps=specialist_view(body.verifier_agent,
                                                 cfg.get(body.verifier_agent))["budget"]["max_steps"],
                    elapsed_ms=0,
                    summary={**evidence, "passed": passed,
                             "note": "passed is null until executor steps "
                                     "complete in the Phase 3 runtime"},
                    completed_at=_now())
    session.add(vrun); session.commit(); session.refresh(vrun)
    return _run_pub(vrun)


# --- MCP surface ----------------------------------------------------------
@mcp_router.get("/server-info")
def mcp_server_info(current_user: CurrentUserDep):
    return {"name": "aegis-mcp", "version": "phase7",
            "protocol": "MCP-compatible manifest/call surface (HTTP JSON)",
            "capabilities": {"tools": True, "resources": False, "prompts": False},
            "policy_routed": True,
            "note": "Every call routes through Phase 1 policy/approval. "
                    "This is not a stdio MCP server and does not federate."}


@mcp_router.get("/tools")
def mcp_tools(current_user: CurrentUserDep):
    return {"tools": mcp_manifest(TOOLS)}


class McpCall(BaseModel):
    name: str
    arguments: dict = Field(default_factory=dict)
    # Extra client flags (approved/risk_level/...) are accepted in the
    # envelope only to prove they are ignored; they never authorise.
    model_config = {"extra": "allow"}


@mcp_router.post("/call")
def mcp_call(body: McpCall, session: SessionDep, current_user: CurrentUserDep):
    if body.name not in TOOLS:
        raise HTTPException(403, "Tool not allowlisted")
    args = {k: v for k, v in (body.arguments or {}).items()
            if k not in ("approved", "approval_id", "risk_level", "bypass")}
    out = tools_execute(ToolRequest(tool=body.name, arguments=args),
                        session, current_user)
    return {"mcp": True, "policy_routed": True, **out}


class McpServerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    url: str = Field(..., max_length=512)


def _server_pub(s):
    return {"id": str(s.id), "name": s.name, "url": s.url,
            "enabled": s.enabled, "status": s.status,
            "last_checked_at": s.last_checked_at, "last_error": s.last_error,
            "created_at": s.created_at}


@mcp_router.post("/servers", status_code=201)
def register_mcp_server(body: McpServerCreate, session: SessionDep,
                        current_user: CurrentUserDep):
    ok, reason = validate_external_url(body.url)
    if not ok:
        raise HTTPException(422, f"SSRF guard: {reason}")
    existing = session.execute(select(McpServer).where(
        McpServer.user_id == current_user.id,
        McpServer.url == body.url)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(409, "MCP server URL already registered")
    s = McpServer(user_id=current_user.id, name=body.name.strip(), url=body.url)
    session.add(s); session.commit(); session.refresh(s)
    return {**_server_pub(s),
            "note": "Metadata only; not fetched. Health check is explicit."}


@mcp_router.get("/servers")
def list_mcp_servers(session: SessionDep, current_user: CurrentUserDep,
                     limit: int = Query(50, ge=1, le=200),
                     offset: int = Query(0, ge=0, le=100000)):
    rows = session.execute(select(McpServer).where(
        McpServer.user_id == current_user.id)
        .order_by(McpServer.created_at.desc()).limit(limit).offset(offset)).scalars().all()
    return {"servers": [_server_pub(s) for s in rows]}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


@mcp_router.post("/servers/{server_id}/health")
def mcp_health(server_id: uuid.UUID, session: SessionDep,
               current_user: CurrentUserDep):
    """Explicit health check only, SSRF-guarded: re-validate URL,
    require all resolved IPs public, no redirects, short timeout,
    bounded read. Residual DNS-rebinding TOCTOU is documented."""
    s = session.execute(select(McpServer).where(
        McpServer.id == server_id,
        McpServer.user_id == current_user.id)).scalar_one_or_none()
    if s is None:
        raise HTTPException(404, "MCP server not found")
    ok, reason = validate_external_url(s.url)
    if not ok:
        s.status, s.last_error = "blocked", reason
        session.add(s); session.commit()
        raise HTTPException(422, f"SSRF guard: {reason}")
    host = urlparse(s.url).hostname
    try:
        ok, reason = resolved_ips_are_public(host)
    except Exception as e:
        ok, reason = False, f"DNS resolution failed: {type(e).__name__}"
    if not ok:
        s.status, s.last_error, s.last_checked_at = "blocked", reason, _now()
        session.add(s); session.commit()
        return {**_server_pub(s), "reachable": False}
    try:
        opener = urllib.request.build_opener(_NoRedirect)
        req = urllib.request.Request(s.url, method="GET",
                                     headers={"User-Agent": "AEGIS-MCP-health/phase7"})
        with opener.open(req, timeout=3) as resp:
            resp.read(65536)
            code = resp.status
        s.status, s.last_error = "reachable", None
        reachable = True
    except Exception as e:
        code, reachable = None, False
        s.status, s.last_error = "unreachable", type(e).__name__
    s.last_checked_at = _now()
    session.add(s); session.commit(); session.refresh(s)
    return {**_server_pub(s), "reachable": reachable, "http_status": code}


# --- A2A (partial) ---------------------------------------------------------
@a2a_router.get("/agent-card")
def agent_card(session: SessionDep, current_user: CurrentUserDep):
    enabled, cfg = _enabled(session, current_user)
    return {"name": "AEGIS", "description": "Autonomous Executive & General "
            "Intelligence System (owner-scoped instance)",
            "version": "phase7", "protocol": "A2A-style agent card (partial)",
            "federation_status": "planned_partial",
            "authentication": {"scheme": "bearer"},
            "capabilities": {"streaming": False, "push_notifications": False,
                             "delegation_inbox": True,
                             "external_execution": False},
            "skills": [{"id": k, "name": SPECIALISTS[k]["title"],
                        "capabilities": SPECIALISTS[k]["capabilities"]}
                       for k in SPECIALISTS if k in enabled],
            "note": "No secrets in this card. Delegation requests are "
                    "recorded behind owner approval; nothing federates "
                    "or executes externally in Phase 7."}


class A2aCreate(BaseModel):
    from_agent: str = Field(..., min_length=1, max_length=128)
    capability: str = Field(..., min_length=1, max_length=64)
    summary: str = Field(..., min_length=1, max_length=2000)


def _a2a_pub(r):
    return {"id": str(r.id), "from_agent": r.from_agent,
            "capability": r.capability, "summary": r.summary,
            "status": r.status, "created_at": r.created_at,
            "decided_at": r.decided_at}


@a2a_router.post("/delegations", status_code=201)
def create_a2a(body: A2aCreate, session: SessionDep,
               current_user: CurrentUserDep):
    known = set(SPECIALISTS) | {c for d in SPECIALISTS.values()
                                for c in d["capabilities"]}
    if body.capability not in known:
        raise HTTPException(422, "Unknown capability")
    if contains_secret(body.summary) or contains_secret(body.from_agent):
        raise HTTPException(422, "Delegation looks like it contains a secret")
    r = A2aDelegationRequest(user_id=current_user.id,
                             from_agent=body.from_agent.strip(),
                             capability=body.capability,
                             summary=body.summary.strip())
    session.add(r); session.commit(); session.refresh(r)
    create_notification(session, current_user.id, "approval_needed",
                        f"A2A delegation request: {body.capability}",
                        "An external delegation request awaits your decision.",
                        ref_type="a2a", ref_id=r.id,
                        dedupe_key=f"a2a-request:{r.id}")
    return _a2a_pub(r)


@a2a_router.get("/delegations")
def list_a2a(session: SessionDep, current_user: CurrentUserDep,
             limit: int = Query(50, ge=1, le=200),
             offset: int = Query(0, ge=0, le=100000)):
    rows = session.execute(select(A2aDelegationRequest).where(
        A2aDelegationRequest.user_id == current_user.id)
        .order_by(A2aDelegationRequest.created_at.desc()).limit(limit).offset(offset)).scalars().all()
    return {"delegations": [_a2a_pub(r) for r in rows],
            "federation_status": "planned_partial"}


def _decide_a2a(session, user, rid, approve):
    r = session.execute(select(A2aDelegationRequest).where(
        A2aDelegationRequest.id == rid,
        A2aDelegationRequest.user_id == user.id)).scalar_one_or_none()
    if r is None:
        raise HTTPException(404, "Delegation request not found")
    if r.status != "pending_approval":
        raise HTTPException(409, f"Delegation is {r.status}")
    r.status = "accepted_not_executed" if approve else "denied"
    r.decided_at = _now()
    session.add(r); session.commit(); session.refresh(r)
    return {**_a2a_pub(r),
            "note": "Accepted as a record only; no external federation or "
                    "execution happens in Phase 7." if approve else "Denied."}


@a2a_router.post("/delegations/{request_id}/approve")
def approve_a2a(request_id: uuid.UUID, session: SessionDep,
                current_user: CurrentUserDep):
    return _decide_a2a(session, current_user, request_id, True)


@a2a_router.post("/delegations/{request_id}/deny")
def deny_a2a(request_id: uuid.UUID, session: SessionDep,
             current_user: CurrentUserDep):
    return _decide_a2a(session, current_user, request_id, False)


# --- Sentinel full ---------------------------------------------------------
@sentinel_router.get("/profiles")
def sentinel_profiles(current_user: CurrentUserDep):
    return {"profiles": [{"name": k, "kinds": v}
                         for k, v in SCAN_PROFILES.items()],
            "lifecycle": ["open", "triaged", "fixed", "verified", "wontfix"],
            "vulnerability_status": "unknown",
            "note": "SCA-lite is pin analysis only; no CVE feed, no fake "
                    "vulnerability claims. No DAST/exploitation."}


@sentinel_router.get("/dashboard")
def sentinel_dashboard(session: SessionDep, current_user: CurrentUserDep):
    findings = session.execute(select(SentinelFinding).where(
        SentinelFinding.user_id == current_user.id)).scalars().all()
    projects = session.execute(select(Project).where(
        Project.user_id == current_user.id)).scalars().all()
    def count(pred):
        return sum(1 for f in findings if pred(f))
    return {
        "projects": len(projects),
        "projects_scanned": sum(1 for p in projects if p.last_scanned_at),
        "findings_total": len(findings),
        "by_severity": {s: count(lambda f, s=s: f.severity == s)
                        for s in ("critical", "high", "medium", "low")},
        "by_status": {s: count(lambda f, s=s: f.status == s) for s in
                      ("open", "triaged", "acknowledged", "fixed", "resolved",
                       "verified", "wontfix", "false_positive")},
        "by_kind": {k: count(lambda f, k=k: f.kind == k) for k in
                    ("secret", "sast", "container", "iac", "sca")},
        "open_critical_high": count(lambda f: f.status in
                                    ("open", "triaged", "acknowledged")
                                    and f.severity in ("critical", "high")),
        "vulnerability_status": "unknown"}


@sentinel_router.post("/projects/{project_id}/rescan")
def sentinel_rescan(project_id: uuid.UUID, session: SessionDep,
                    current_user: CurrentUserDep,
                    body: ScanRequest | None = None):
    return engineering_scan(project_id, session, current_user, body)


@sentinel_router.get("/projects/{project_id}/threat-model")
def sentinel_threat_model(project_id: uuid.UUID, session: SessionDep,
                          current_user: CurrentUserDep):
    p = _get_project(session, current_user, project_id)
    if not p.profile:
        raise HTTPException(409, "Project has not been scanned yet")
    return {"project_id": str(p.id), **threat_model(p.profile)}


# --- Simulation Lab ---------------------------------------------------------
class SimulationRequest(BaseModel):
    kind: str = Field(..., pattern="^(dependency_change|config_experiment)$")
    dependency: str | None = Field(None, max_length=128)
    new_spec: str | None = Field(None, max_length=128)
    file: str | None = Field(None, max_length=512)
    content: str | None = Field(None, max_length=512 * 1024)


def _hash_tree(root: Path):
    out = {}
    if root.exists():
        for p in sorted(root.rglob("*")):
            if p.is_file() and not p.is_symlink():
                out[p.relative_to(root).as_posix()] = hashlib.sha256(
                    p.read_bytes()).hexdigest()
    return out


@simulation_router.post("/projects/{project_id}/run", status_code=201)
def run_simulation(project_id: uuid.UUID, body: SimulationRequest,
                   session: SessionDep, current_user: CurrentUserDep):
    """Run on a disposable copy of the snapshot. Original is hashed
    before/after and never written."""
    _check_halted(current_user)
    p = _get_project(session, current_user, project_id)
    src = _project_dir(current_user, p.id)
    if not src.exists() or not any(src.rglob("*")):
        raise HTTPException(409, "Project sandbox is empty; upload files first")
    before = _hash_tree(src)
    sim_root = (_root(current_user) / "simulations" / str(uuid.uuid4())).resolve()
    if _root(current_user) not in sim_root.parents:
        raise HTTPException(403, "Path outside authorized root")
    try:
        shutil.copytree(src, sim_root)
        changes, manifest_diff = {}, []
        if body.kind == "dependency_change":
            if not body.dependency or body.new_spec is None:
                raise HTTPException(422, "dependency and new_spec required")
            changed_files = []
            for manifest in ("requirements.txt", "package.json",
                             "pyproject.toml"):
                mp = sim_root / manifest
                if not mp.is_file():
                    continue
                text = mp.read_text(encoding="utf-8", errors="ignore")
                if manifest == "package.json":
                    try:
                        data = json.loads(text)
                    except Exception:
                        continue
                    hit = False
                    for section in ("dependencies", "devDependencies"):
                        if body.dependency in (data.get(section) or {}):
                            manifest_diff.append(
                                {"file": manifest, "dependency": body.dependency,
                                 "from": data[section][body.dependency],
                                 "to": body.new_spec})
                            data[section][body.dependency] = body.new_spec
                            hit = True
                    if hit:
                        mp.write_text(json.dumps(data, indent=2))
                        changed_files.append(manifest)
                else:
                    pat = re.compile(r"(?im)^([ \t]*" + re.escape(body.dependency) +
                                     r"(?:\[[^\]]*\])?[ \t]*)(?:==|>=|<=|~=|>|<)?[^\s\"',]*")
                    new_text, n = pat.subn(
                        lambda m: m.group(1) + body.new_spec, text, count=1)
                    if n:
                        manifest_diff.append(
                            {"file": manifest, "dependency": body.dependency,
                             "to": body.new_spec})
                        mp.write_text(new_text)
                        changed_files.append(manifest)
            if not changed_files:
                raise HTTPException(422, f"Dependency {body.dependency} not "
                                         "found in a root manifest")
            changes = {"dependency": body.dependency, "new_spec": body.new_spec}
        else:
            if not body.file or body.content is None:
                raise HTTPException(422, "file and content required")
            rel = PurePosixPath(body.file.replace("\\", "/"))
            if rel.is_absolute() or ".." in rel.parts or not rel.parts:
                raise HTTPException(422, "Invalid file path")
            dest = (sim_root / Path(*rel.parts)).resolve()
            if sim_root not in dest.parents:
                raise HTTPException(403, "Path outside simulation sandbox")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(body.content, encoding="utf-8")
            changed_files = [rel.as_posix()]
            changes = {"file": body.file}
        sim = scan_project(sim_root)
        original_profile = p.profile or scan_project(src)["profile"]
        impact = impact_analysis(original_profile, changed_files)
        dep_users = sorted(f for f, mods in
                           (original_profile.get("external_imports") or {}).items()
                           if body.dependency and any(
                               m.split(".")[0].lower() ==
                               body.dependency.lower().replace("-", "_")
                               for m in mods))
        result = {
            "label": "simulation", "kind": body.kind, "changes": changes,
            "manifest_diff": manifest_diff,
            "changed_files_in_copy": changed_files,
            "simulated_profile_summary": {
                "file_count": sim["profile"]["file_count"],
                "finding_count": len(sim["findings"]),
                "dependencies": sim["profile"]["dependencies"]},
            "simulated_findings": sim["findings"][:50],
            "impact": impact, "dependency_importers": dep_users,
            "vulnerability_status": "unknown",
            "note": "Simulation on a disposable copy; the original "
                    "project was not modified and nothing was deployed."}
    finally:
        shutil.rmtree(sim_root, ignore_errors=True)
    after = _hash_tree(src)
    result["original_unchanged"] = (before == after)
    if not result["original_unchanged"]:
        raise HTTPException(500, "Simulation isolation violated")
    run = SimulationRun(user_id=current_user.id, project_id=p.id,
                        kind=body.kind, changes=changes, result=result)
    session.add(run); session.commit(); session.refresh(run)
    record_audit(session, current_user.id, "simulation",
                 f"{body.kind} project {p.id}", "success",
                 {"simulation_id": str(run.id)})
    return {"id": str(run.id), "project_id": str(p.id), "kind": run.kind,
            "status": run.status, "result": result,
            "created_at": run.created_at}


@simulation_router.get("/projects/{project_id}/runs")
def list_simulations(project_id: uuid.UUID, session: SessionDep,
                     current_user: CurrentUserDep,
                     limit: int = Query(50, ge=1, le=200),
                     offset: int = Query(0, ge=0, le=100000)):
    p = _get_project(session, current_user, project_id)
    rows = session.execute(select(SimulationRun).where(
        SimulationRun.project_id == p.id,
        SimulationRun.user_id == current_user.id)
        .order_by(SimulationRun.created_at.desc()).limit(limit).offset(offset)).scalars().all()
    return {"runs": [{"id": str(r.id), "kind": r.kind, "status": r.status,
                      "changes": r.changes, "created_at": r.created_at}
                     for r in rows]}


# --- Proactive checks -------------------------------------------------------
def _proactive_configs(session, user):
    rows = {c.kind: c for c in session.execute(
        select(ProactiveCheckConfig).where(
            ProactiveCheckConfig.user_id == user.id)).scalars().all()}
    out = []
    for kind, spec in PROACTIVE_CHECKS.items():
        c = rows.get(kind)
        out.append({"kind": kind, "title": spec["title"],
                    "description": spec["description"],
                    "enabled": True if c is None else c.enabled,
                    "threshold_days": (spec["default_threshold_days"]
                                       if c is None else c.threshold_days),
                    "last_evaluated_at": c.last_evaluated_at if c else None})
    return out


@proactive_router.get("/checks")
def list_proactive(session: SessionDep, current_user: CurrentUserDep):
    return {"checks": _proactive_configs(session, current_user),
            "scheduling": "on_demand_only",
            "note": "No background daemon; evaluate explicitly (or from a "
                    "future scheduled job) to produce inbox notifications."}


class ProactiveUpdate(BaseModel):
    enabled: bool | None = None
    threshold_days: int | None = Field(None, ge=0, le=365)


@proactive_router.patch("/checks/{kind}")
def update_proactive(kind: str, body: ProactiveUpdate, session: SessionDep,
                     current_user: CurrentUserDep):
    if kind not in PROACTIVE_CHECKS:
        raise HTTPException(404, "Proactive check not found")
    c = session.execute(select(ProactiveCheckConfig).where(
        ProactiveCheckConfig.user_id == current_user.id,
        ProactiveCheckConfig.kind == kind)).scalar_one_or_none()
    if c is None:
        c = ProactiveCheckConfig(
            user_id=current_user.id, kind=kind,
            threshold_days=PROACTIVE_CHECKS[kind]["default_threshold_days"])
    if body.enabled is not None:
        c.enabled = body.enabled
    if body.threshold_days is not None:
        c.threshold_days = body.threshold_days
    session.add(c); session.commit()
    return {"checks": _proactive_configs(session, current_user)}


@proactive_router.post("/evaluate")
def evaluate_proactive(session: SessionDep, current_user: CurrentUserDep):
    now = _now()
    bucket = now.date().isoformat()
    created, existing, evaluated = [], 0, []
    for cfg in _proactive_configs(session, current_user):
        if not cfg["enabled"]:
            continue
        evaluated.append(cfg["kind"])
        cutoff = now - timedelta(days=cfg["threshold_days"])
        hits = []  # (ref_type, ref_id, title, body)
        if cfg["kind"] in ("project_rescan_due", "dependency_stale"):
            projects = session.execute(select(Project).where(
                Project.user_id == current_user.id)).scalars().all()
            for p in projects:
                if cfg["kind"] == "project_rescan_due":
                    ref = _aware(p.last_scanned_at or p.created_at)
                    if ref and ref <= cutoff:
                        hits.append(("project", p.id,
                                     f"Rescan due: {p.name}",
                                     "Project has not been scanned within "
                                     f"{cfg['threshold_days']} days."))
                else:
                    deps = (p.profile or {}).get("dependencies") or []
                    unpinned = [d["name"] for d in deps if not d.get("pinned")]
                    if unpinned:
                        hits.append(("project", p.id,
                                     f"Dependency review: {p.name}",
                                     f"Unpinned: {', '.join(unpinned[:10])}. "
                                     "Vulnerability status unknown (no SCA feed)."))
        elif cfg["kind"] == "task_stale":
            tasks = session.execute(select(AgentTask).where(
                AgentTask.user_id == current_user.id,
                AgentTask.status.in_(("pending", "awaiting_approval")))).scalars().all()
            for t in tasks:
                if _aware(t.created_at) and _aware(t.created_at) <= cutoff:
                    hits.append(("task", t.id, f"Stale task: {t.title}",
                                 f"Task has been {t.status} beyond "
                                 f"{cfg['threshold_days']} days."))
        for ref_type, ref_id, title, body_text in hits:
            key = f"proactive:{cfg['kind']}:{ref_id}:{bucket}"
            before = session.execute(select(Notification).where(
                Notification.user_id == current_user.id,
                Notification.dedupe_key == key)).scalar_one_or_none()
            n = create_notification(session, current_user.id, "system", title,
                                    body_text, ref_type=ref_type,
                                    ref_id=ref_id, dedupe_key=key)
            if before is None:
                created.append({"kind": cfg["kind"], "notification_id": str(n.id),
                                "title": title})
            else:
                existing += 1
        row = session.execute(select(ProactiveCheckConfig).where(
            ProactiveCheckConfig.user_id == current_user.id,
            ProactiveCheckConfig.kind == cfg["kind"])).scalar_one_or_none()
        if row is None:
            row = ProactiveCheckConfig(user_id=current_user.id, kind=cfg["kind"],
                                       threshold_days=cfg["threshold_days"])
        row.last_evaluated_at = now
        session.add(row)
    session.commit()
    return {"evaluated": evaluated, "created": created,
            "created_count": len(created), "deduped_count": existing,
            "scheduling": "on_demand_only"}
