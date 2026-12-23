"""AEGIS agent runtime (Phase 3).

Durable task graph over the allowlisted tools: dependency-ordered steps,
policy decision per step, approval pause/resume (action-bound records from
Phase 1, output captured so resume never re-executes), bounded retries,
checkpoint after every step, crash recovery of stale running steps,
budgets (max steps / deadline), emergency-stop honouring, and an
independent verifier that checks acceptance criteria against actual step
outputs — never the agent's summary.

Execution is sequential in dependency order in-process. Parallel workers,
LangGraph and specialist agents are later phases; nothing here claims them.
Model-proposed steps enter only as structured, validated plans; the model
never executes anything directly.
"""
import hashlib
import json
import time
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select

from core.audit import record_audit
from core.config import settings
from core.notifications import create_notification
from core.policy import decide_tool
from db.models import AgentTask, ApprovalRequest, TaskStep

TERMINAL = {"completed", "failed", "cancelled"}


def validate_plan(steps, tools, max_steps):
    """Validate a structured plan. Returns normalised step dicts."""
    if not steps:
        raise HTTPException(422, "plan requires at least one step")
    if len(steps) > max_steps:
        raise HTTPException(422, f"plan exceeds budget of {max_steps} steps")
    numbers = set()
    out = []
    for i, st in enumerate(steps, start=1):
        tool = st.get("tool_name") or st.get("tool")
        if tool not in tools:
            raise HTTPException(422, f"step {i}: tool not allowlisted: {tool}")
        deps = st.get("depends_on") or []
        if not all(isinstance(d, int) and 1 <= d < i for d in deps):
            raise HTTPException(422, f"step {i}: depends_on must reference earlier steps")
        args = st.get("arguments") or st.get("input_data") or {}
        if not isinstance(args, dict):
            raise HTTPException(422, f"step {i}: arguments must be an object")
        numbers.add(i)
        out.append({"step_number": i, "tool_name": tool, "input_data": args,
                    "depends_on": sorted(set(deps)),
                    "max_attempts": max(1, min(int(st.get("max_attempts") or 2), 5))})
    return out


def _checkpoint(session, task, steps):
    done = [s.step_number for s in steps if s.status == "completed"]
    digest = hashlib.sha256(json.dumps(
        {str(s.step_number): s.output_data for s in steps if s.status == "completed"},
        sort_keys=True, default=str).encode()).hexdigest()
    task.checkpoint = {"completed_step_numbers": done, "outputs_hash": digest,
                       "at": datetime.now(timezone.utc).isoformat()}
    session.add(task)
    session.commit()


def verify(task, steps):
    """Independent verification against real outputs. Returns (ok, evidence)."""
    criteria = task.acceptance_criteria or [{"type": "all_steps_completed"}]
    by_number = {s.step_number: s for s in steps}
    evidence = []
    for c in criteria:
        kind = c.get("type")
        if kind == "all_steps_completed":
            ok = all(s.status == "completed" for s in steps)
            evidence.append({"criterion": kind, "passed": ok})
        elif kind == "step_completed":
            s = by_number.get(c.get("step"))
            ok = bool(s and s.status == "completed")
            evidence.append({"criterion": kind, "step": c.get("step"), "passed": ok})
        elif kind == "output_contains":
            s = by_number.get(c.get("step"))
            blob = json.dumps(s.output_data, default=str) if s else ""
            ok = bool(s and c.get("text", "") in blob)
            evidence.append({"criterion": kind, "step": c.get("step"),
                             "text": c.get("text"), "passed": ok})
        else:
            evidence.append({"criterion": kind, "passed": False,
                             "error": "unknown criterion type"})
    return all(e["passed"] for e in evidence), evidence


def run_task(session, user, task):
    """Execute/resume a task. Idempotent: completed steps never re-run."""
    from api.tools import TOOLS, _args_hash, _run_tool  # avoid import cycle

    if task.status in TERMINAL:
        return task
    if getattr(user, "execution_halted", False):
        raise HTTPException(423, "Emergency stop is active for this account")
    steps = session.execute(select(TaskStep).where(TaskStep.task_id == task.id)
                            .order_by(TaskStep.step_number)).scalars().all()
    if not steps:
        task.status, task.error = "failed", "task has no planned steps"
        session.add(task); session.commit(); return task
    # Crash recovery: a step left 'running' by a dead process is retryable.
    for s in steps:
        if s.status == "running":
            s.status = "pending"; session.add(s)
    task.status = "running"
    task.started_at = task.started_at or datetime.now(timezone.utc)
    session.add(task); session.commit()
    record_audit(session, user.id, "agent_task", f"task {task.id} run", "success",
                 {"task_id": str(task.id)})
    deadline = time.monotonic() + (task.deadline_seconds or 300)

    while True:
        pending = [s for s in steps if s.status in ("pending", "awaiting_approval")]
        if not pending:
            break
        if time.monotonic() > deadline:
            task.status, task.error = "failed", "deadline budget exceeded"
            session.add(task); session.commit(); return task
        done_numbers = {s.step_number for s in steps if s.status == "completed"}
        ready = [s for s in pending
                 if all(d in done_numbers for d in (s.depends_on or []))]
        if not ready:
            task.status, task.error = "failed", "no runnable steps (dependency failed or cycle)"
            session.add(task); session.commit(); return task
        step = ready[0]

        if step.status == "awaiting_approval":
            rec = session.get(ApprovalRequest, step.approval_id) if step.approval_id else None
            if rec is None or rec.status == "pending":
                task.status = "awaiting_approval"
                session.add(task); session.commit(); return task
            if rec.status != "executed":
                step.status, step.error = "failed", f"approval {rec.status}"
                task.status, task.error = "failed", f"step {step.step_number} approval {rec.status}"
                session.add_all([step, task]); session.commit(); return task
            # Approved and already executed once: adopt captured output.
            step.output_data = (rec.result or {}).get("result", rec.result)
            step.status = "completed"
            step.completed_at = datetime.now(timezone.utc)
            session.add(step); session.commit()
            _checkpoint(session, task, steps)
            continue

        risk = TOOLS[step.tool_name]
        decision = decide_tool(step.tool_name, risk,
                               execution_halted=bool(getattr(user, "execution_halted", False)))
        if decision.outcome in ("halted", "blocked"):
            step.status, step.error = "failed", decision.reason
            task.status, task.error = "failed", decision.reason
            session.add_all([step, task]); session.commit(); return task
        if decision.outcome == "approval_required":
            rec = ApprovalRequest(
                user_id=user.id, session_id=getattr(user, "_session_id", None),
                tool=step.tool_name, arguments=step.input_data or {},
                arguments_hash=_args_hash(step.input_data or {}), risk_level=risk,
                status="pending", task_step_id=step.id,
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.approval_ttl_minutes))
            session.add(rec); session.commit(); session.refresh(rec)
            step.approval_id, step.status = rec.id, "awaiting_approval"
            task.status = "awaiting_approval"
            session.add_all([step, task]); session.commit()
            record_audit(session, user.id, "agent_task",
                         f"task {task.id} awaiting approval", "approval_required",
                         {"task_id": str(task.id), "approval_id": str(rec.id)})
            create_notification(
                session, user.id, "approval_needed",
                f"Approval needed: {step.tool_name}",
                f"Task '{task.title}' is waiting for your approval.",
                ref_type="approval", ref_id=rec.id,
                dedupe_key=f"approval-needed:{rec.id}")
            return task

        step.attempts += 1
        step.status = "running"
        step.started_at = datetime.now(timezone.utc)
        session.add(step); session.commit()
        try:
            out = _run_tool(step.tool_name, dict(step.input_data or {}), session, user)
        except HTTPException as e:
            step.error = str(e.detail)
            if step.attempts < step.max_attempts:
                step.status = "pending"  # bounded retry
                session.add(step); session.commit(); continue
            step.status = "failed"
            task.status = "failed"
            task.error = f"step {step.step_number} ({step.tool_name}) failed: {e.detail}"
            session.add_all([step, task]); session.commit()
            _checkpoint(session, task, steps)
            return task
        step.output_data = out.get("result", out)
        step.status = "completed"
        step.error = None
        step.completed_at = datetime.now(timezone.utc)
        session.add(step); session.commit()
        _checkpoint(session, task, steps)

    task.status = "verifying"
    session.add(task); session.commit()
    ok, evidence = verify(task, steps)
    task.result = {"verified": ok, "evidence": evidence}
    task.status = "completed" if ok else "failed"
    if not ok:
        task.error = "acceptance criteria not met"
    task.completed_at = datetime.now(timezone.utc)
    session.add(task); session.commit()
    record_audit(session, user.id, "agent_task", f"task {task.id} {task.status}",
                 "success" if ok else "failed", {"task_id": str(task.id)})
    create_notification(
        session, user.id,
        "task_completed" if ok else "task_failed",
        f"Task {task.status}: {task.title}",
        task.error, ref_type="task", ref_id=task.id,
        dedupe_key=f"task-{task.status}:{task.id}")
    return task
