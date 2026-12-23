"""Phase 6 device ecosystem API (web PWA + Android phone only).

Owner-scoped throughout (cross-user = 404). Pairing codes, handoff
codes and device credentials are shown once and stored hashed only.
Device commands are a closed allowlist (core/devices.py) -- no shell,
no accessibility automation. Emergency stop blocks command dispatch
and job execution. Server jobs execute allowlisted tools only through
the Phase 1 policy/approval path; device job results are labelled
device-reported, never server-verified.
"""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Header, HTTPException, Query, Request
from sqlalchemy import select, update

from api.deps import CurrentUserDep, SessionDep
from api.schemas import (CommandAck, DeviceCommandCreate, DeviceRegister,
                         DeviceUpdate, ExecutionJobCreate, HandoffCreate,
                         HandoffRedeem, Heartbeat, JobComplete,
                         PairingCodeCreate, PairingRedeem)
from core.audit import record_audit
from core.devices import (CODE_ATTEMPT_LIMIT, CODE_ATTEMPT_WINDOW_MINUTES,
                          COMMAND_TYPES, CREDENTIAL_TTL_DAYS,
                          DEFAULT_PERMISSIONS, HANDOFF_TTL_MINUTES,
                          JOB_LEASE_MINUTES, JOB_TTL_MINUTES,
                          PAIRING_TTL_MINUTES, bounded_json, code_hash,
                          fingerprint_hash, hash_secret, new_device_credential,
                          new_handoff_code, new_pairing_code,
                          valid_permissions, validate_command_payload)
from core.memory import contains_secret
from core.notifications import create_notification
from core.policy import decide_tool
from db.models import (AgentTask, ApprovalRequest, CodeAttempt, Conversation,
                       Device, DeviceCommand, ExecutionJob, PairingCode,
                       SessionHandoff, User)

router = APIRouter(tags=["devices"])


def _now():
    return datetime.now(timezone.utc)


def _aware(dt):
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _uuid(value, what="id"):
    try:
        return uuid.UUID(str(value))
    except Exception:
        raise HTTPException(422, f"Invalid {what}")


def _fp(body):
    if getattr(body, "fingerprint_hash", None):
        return body.fingerprint_hash.lower()
    if getattr(body, "fingerprint", None):
        return fingerprint_hash(body.fingerprint)
    return None


def _device_pub(d):
    last = _aware(d.last_seen_at)
    online = bool(d.revoked_at is None and last
                  and (_now() - last) <= timedelta(minutes=5))
    return {
        "id": str(d.id), "device_name": d.device_name,
        "device_type": d.device_type, "platform": d.platform,
        "platform_version": d.platform_version,
        "device_status": d.device_status, "online": online,
        "trust_level": d.trust_level, "permissions": d.permissions or [],
        "paired": d.paired_at is not None and d.revoked_at is None,
        "paired_at": _aware(d.paired_at), "revoked_at": _aware(d.revoked_at),
        "credential_expires_at": _aware(d.credential_expires_at),
        "fingerprint_hash_prefix": (d.fingerprint_hash[:12]
                                    if d.fingerprint_hash else None),
        "app_version": d.app_version, "battery_percent": d.battery_percent,
        "last_seen_at": last, "created_at": _aware(d.created_at),
    }


def _get_device(session, user, device_id):
    d = session.execute(select(Device).where(
        Device.id == device_id, Device.user_id == user.id)).scalar_one_or_none()
    if d is None:
        raise HTTPException(404, "Device not found")
    return d


def _issue_credential(session, device):
    credential = new_device_credential()
    device.credential_hash = hash_secret(credential)
    device.credential_expires_at = _now() + timedelta(days=CREDENTIAL_TTL_DAYS)
    device.revoked_at = None
    session.add(device)
    return credential


def _device_from_credential(session, credential):
    if not credential:
        raise HTTPException(401, "Device credential required "
                                 "(X-Device-Credential header)")
    d = session.execute(select(Device).where(
        Device.credential_hash == hash_secret(credential))).scalar_one_or_none()
    if d is None or d.revoked_at is not None:
        raise HTTPException(401, "Invalid or revoked device credential")
    exp = _aware(d.credential_expires_at)
    if exp is not None and exp <= _now():
        raise HTTPException(401, "Device credential expired; re-pair the device")
    return d


def _check_attempt_limit(session, request, kind):
    ip = (request.client.host if request.client else "unknown")
    ip_hash = hash_secret("aegis-ip:" + ip)
    since = _now() - timedelta(minutes=CODE_ATTEMPT_WINDOW_MINUTES)
    failures = session.execute(select(CodeAttempt).where(
        CodeAttempt.kind == kind, CodeAttempt.ip_hash == ip_hash,
        CodeAttempt.created_at >= since)).scalars().all()
    if len(failures) >= CODE_ATTEMPT_LIMIT:
        raise HTTPException(429, "Too many failed code attempts; "
                                 "wait and try again")
    return ip_hash


def _record_failure(session, kind, ip_hash):
    session.add(CodeAttempt(kind=kind, ip_hash=ip_hash, created_at=_now()))
    session.commit()


@router.post("/register")
def register_device(body: DeviceRegister, session: SessionDep,
                    current_user: CurrentUserDep):
    """Register this web/Android client. Idempotent by fingerprint hash:
    re-registering the same device returns the existing row instead of
    piling up duplicates (the old endpoint created a row every tap)."""
    fp = _fp(body)
    if fp:
        existing = session.execute(select(Device).where(
            Device.user_id == current_user.id,
            Device.fingerprint_hash == fp,
            Device.revoked_at.is_(None))).scalar_one_or_none()
        if existing is not None:
            existing.device_name = body.device_name
            existing.platform_version = body.platform_version
            existing.last_seen_at = _now()
            existing.device_status = "online"
            session.add(existing); session.commit(); session.refresh(existing)
            return _device_pub(existing)
    d = Device(user_id=current_user.id, device_name=body.device_name,
               device_type=body.device_type, platform=body.platform,
               platform_version=body.platform_version,
               device_status="online", fingerprint_hash=fp,
               trust_level="registered", permissions=list(DEFAULT_PERMISSIONS),
               last_seen_at=_now())
    session.add(d); session.commit(); session.refresh(d)
    record_audit(session, current_user.id, "device", "device_registered",
                 "success", {"device_id": str(d.id), "platform": d.platform},
                 device_id=d.id)
    return _device_pub(d)


@router.get("")
@router.get("/", include_in_schema=False)
def list_devices(session: SessionDep, current_user: CurrentUserDep,
                 limit: int = Query(50, ge=1, le=200),
                 offset: int = Query(0, ge=0, le=100000)):
    rows = session.execute(select(Device).where(
        Device.user_id == current_user.id)
        .order_by(Device.created_at).limit(limit).offset(offset)).scalars().all()
    return [_device_pub(d) for d in rows]


@router.post("/pairing-codes", status_code=201)
def create_pairing_code(body: PairingCodeCreate, session: SessionDep,
                        current_user: CurrentUserDep):
    try:
        permissions = valid_permissions(body.permissions)
    except ValueError as e:
        raise HTTPException(422, str(e))
    code = new_pairing_code()
    rec = PairingCode(user_id=current_user.id, code_hash=code_hash(code),
                      platform=body.platform, permissions=permissions,
                      trust_level=body.trust_level, status="pending",
                      expires_at=_now() + timedelta(minutes=PAIRING_TTL_MINUTES))
    session.add(rec); session.commit(); session.refresh(rec)
    record_audit(session, current_user.id, "device", "pairing_code_created",
                 "success", {"pairing_id": str(rec.id),
                             "permissions": permissions})
    return {"pairing_id": str(rec.id), "code": code,
            "expires_at": _aware(rec.expires_at),
            "permissions": permissions, "platform": body.platform,
            "note": "Shown once. Enter it on the new device within "
                    f"{PAIRING_TTL_MINUTES} minutes; it works once."}


@router.post("/pairing/redeem", status_code=201)
def redeem_pairing_code(body: PairingRedeem, request: Request,
                        session: SessionDep):
    """Unauthenticated by design (the new device has no session yet):
    the single-use, short-lived, hashed code + attempt rate limit is
    the credential. Returns the device credential exactly once."""
    ip_hash = _check_attempt_limit(session, request, "pairing")
    rec = session.execute(select(PairingCode).where(
        PairingCode.code_hash == code_hash(body.code))).scalar_one_or_none()
    if rec is None or rec.status != "pending":
        _record_failure(session, "pairing", ip_hash)
        raise HTTPException(404, "Pairing code not found or already used")
    if _aware(rec.expires_at) <= _now():
        rec.status = "expired"; session.add(rec); session.commit()
        _record_failure(session, "pairing", ip_hash)
        raise HTTPException(410, "Pairing code expired; create a new one")
    if rec.platform and rec.platform != body.platform:
        _record_failure(session, "pairing", ip_hash)
        raise HTTPException(422, f"This code is for a {rec.platform} device")
    try:
        requested = valid_permissions(body.permissions) \
            if body.permissions is not None else list(rec.permissions or [])
    except ValueError as e:
        raise HTTPException(422, str(e))
    if not set(requested) <= set(rec.permissions or []):
        raise HTTPException(403, "Requested permissions exceed what the "
                                 "pairing code allows")
    fp = _fp(body)
    if fp:
        dup = session.execute(select(Device).where(
            Device.user_id == rec.user_id, Device.fingerprint_hash == fp,
            Device.revoked_at.is_(None))).scalar_one_or_none()
        if dup is not None:
            raise HTTPException(409, "This device is already registered; "
                                     "revoke it first to re-pair")
    claimed = session.execute(update(PairingCode).where(
        PairingCode.id == rec.id, PairingCode.status == "pending")
        .values(status="redeemed", redeemed_at=_now()))
    session.commit()
    if claimed.rowcount != 1:
        _record_failure(session, "pairing", ip_hash)
        raise HTTPException(409, "Pairing code already used")
    d = Device(user_id=rec.user_id, device_name=body.device_name,
               device_type=body.platform, platform=body.platform,
               platform_version=body.platform_version,
               device_status="online", fingerprint_hash=fp,
               trust_level=rec.trust_level, permissions=requested,
               paired_at=_now(), last_seen_at=_now())
    credential = _issue_credential(session, d)
    session.add(d); session.commit(); session.refresh(d)
    rec.device_id = d.id; session.add(rec); session.commit()
    record_audit(session, rec.user_id, "device", "device_paired", "success",
                 {"device_id": str(d.id), "platform": d.platform,
                  "permissions": requested}, device_id=d.id)
    create_notification(session, rec.user_id, "device", "New device paired",
                        f"{d.device_name} ({d.platform}) was paired.",
                        device_id=d.id, ref_type="device", ref_id=d.id,
                        dedupe_key=f"device-paired:{d.id}")
    return {"device": _device_pub(d), "device_credential": credential,
            "note": "Store this credential on the device now; it is shown "
                    "once and only its hash is kept server-side. Send it "
                    "as the X-Device-Credential header."}


@router.get("/me")
def device_me(session: SessionDep,
              x_device_credential: str | None = Header(None)):
    return _device_pub(_device_from_credential(session, x_device_credential))


@router.post("/me/heartbeat")
def device_heartbeat(body: Heartbeat, session: SessionDep,
                     x_device_credential: str | None = Header(None)):
    d = _device_from_credential(session, x_device_credential)
    d.last_seen_at = _now()
    d.device_status = body.status or "online"
    if body.app_version:
        d.app_version = body.app_version
    if body.battery_percent is not None:
        d.battery_percent = body.battery_percent
    session.add(d); session.commit(); session.refresh(d)
    return _device_pub(d)


def _command_pub(c):
    return {"id": str(c.id), "device_id": str(c.device_id),
            "command_type": c.command_type, "payload": c.payload or {},
            "risk_level": c.risk_level, "status": c.status,
            "idempotency_key": c.idempotency_key,
            "result": c.result, "error": c.error,
            "expires_at": _aware(c.expires_at),
            "dispatched_at": _aware(c.dispatched_at),
            "acked_at": _aware(c.acked_at),
            "created_at": _aware(c.created_at)}


def _expire_commands(session, device_id=None):
    q = select(DeviceCommand).where(DeviceCommand.status == "queued")
    if device_id is not None:
        q = q.where(DeviceCommand.device_id == device_id)
    changed = False
    for c in session.execute(q).scalars().all():
        if _aware(c.expires_at) <= _now():
            c.status = "expired"; session.add(c); changed = True
    if changed:
        session.commit()


@router.get("/me/commands")
def poll_commands(session: SessionDep,
                  x_device_credential: str | None = Header(None),
                  limit: int = Query(20, ge=1, le=50)):
    """Device polls for queued commands. Emergency stop blocks dispatch:
    commands stay queued (and expire) instead of being delivered."""
    d = _device_from_credential(session, x_device_credential)
    owner = session.get(User, d.user_id)
    d.last_seen_at = _now(); d.device_status = "online"; session.add(d)
    _expire_commands(session, d.id)
    if owner is not None and owner.execution_halted:
        session.commit()
        return {"halted": True, "commands": [],
                "note": "Emergency stop is active; dispatch blocked."}
    rows = session.execute(select(DeviceCommand).where(
        DeviceCommand.device_id == d.id, DeviceCommand.status == "queued")
        .order_by(DeviceCommand.created_at).limit(limit)).scalars().all()
    for c in rows:
        c.status = "dispatched"; c.dispatched_at = _now(); session.add(c)
    session.commit()
    for c in rows:
        record_audit(session, d.user_id, "device_command",
                     f"command {c.command_type} dispatched", "success",
                     {"command_id": str(c.id)}, device_id=d.id)
    return {"halted": False, "commands": [_command_pub(c) for c in rows]}


@router.post("/me/commands/{command_id}/ack")
def ack_command(command_id: uuid.UUID, body: CommandAck, session: SessionDep,
                x_device_credential: str | None = Header(None)):
    """Idempotent ack: repeating the same terminal ack returns the same
    record; a conflicting terminal ack is 409."""
    d = _device_from_credential(session, x_device_credential)
    c = session.execute(select(DeviceCommand).where(
        DeviceCommand.id == command_id,
        DeviceCommand.device_id == d.id)).scalar_one_or_none()
    if c is None:
        raise HTTPException(404, "Command not found")
    if c.status in ("completed", "failed"):
        if c.status == body.status:
            return _command_pub(c)
        raise HTTPException(409, f"Command already {c.status}")
    if c.status in ("expired", "cancelled"):
        raise HTTPException(409, f"Command is {c.status}")
    try:
        result = bounded_json(body.result)
    except ValueError as e:
        raise HTTPException(422, str(e))
    c.status = body.status; c.result = result; c.error = body.error
    c.acked_at = _now(); d.last_seen_at = _now()
    session.add_all([c, d]); session.commit(); session.refresh(c)
    record_audit(session, d.user_id, "device_command",
                 f"command {c.command_type} {body.status}",
                 "success" if body.status == "completed" else "failed",
                 {"command_id": str(c.id)}, device_id=d.id)
    return _command_pub(c)


def _job_pub(j):
    return {"id": str(j.id),
            "device_id": str(j.device_id) if j.device_id else None,
            "target": j.target, "tool": j.tool,
            "arguments": j.arguments or {}, "risk_level": j.risk_level,
            "status": j.status, "idempotency_key": j.idempotency_key,
            "approval_id": str(j.approval_id) if j.approval_id else None,
            "result": j.result, "error": j.error, "attempts": j.attempts,
            "max_attempts": j.max_attempts,
            "lease_expires_at": _aware(j.lease_expires_at),
            "completed_at": _aware(j.completed_at),
            "expires_at": _aware(j.expires_at),
            "created_at": _aware(j.created_at),
            "result_provenance": ("device-reported" if j.target == "device"
                                  else "server-executed")}


@router.post("/me/jobs/claim")
def claim_job(session: SessionDep,
              x_device_credential: str | None = Header(None)):
    d = _device_from_credential(session, x_device_credential)
    if "execute_jobs" not in (d.permissions or []):
        raise HTTPException(403, "This device does not have the "
                                 "execute_jobs permission")
    owner = session.get(User, d.user_id)
    if owner is not None and owner.execution_halted:
        return {"halted": True, "job": None,
                "note": "Emergency stop is active; no jobs dispatched."}
    now = _now()
    rows = session.execute(select(ExecutionJob).where(
        ExecutionJob.device_id == d.id, ExecutionJob.target == "device",
        ExecutionJob.status.in_(("queued", "claimed")))
        .order_by(ExecutionJob.created_at)).scalars().all()
    for j in rows:
        if _aware(j.expires_at) <= now and j.status == "queued":
            j.status = "expired"; session.add(j); continue
        if j.status == "claimed" and _aware(j.lease_expires_at) \
                and _aware(j.lease_expires_at) > now:
            continue
        if j.attempts >= j.max_attempts:
            j.status = "failed"; j.error = "max attempts exceeded"
            session.add(j); continue
        claimed = session.execute(update(ExecutionJob).where(
            ExecutionJob.id == j.id, ExecutionJob.status == j.status,
            ExecutionJob.attempts == j.attempts)
            .values(status="claimed", attempts=j.attempts + 1,
                    claimed_at=now,
                    lease_expires_at=now + timedelta(minutes=JOB_LEASE_MINUTES)))
        session.commit()
        if claimed.rowcount == 1:
            session.refresh(j)
            d.last_seen_at = now; session.add(d); session.commit()
            record_audit(session, d.user_id, "execution_job",
                         f"job {j.tool} claimed by device", "success",
                         {"job_id": str(j.id)}, device_id=d.id)
            return {"halted": False, "job": _job_pub(j)}
    session.commit()
    return {"halted": False, "job": None}


@router.post("/me/jobs/{job_id}/complete")
def complete_job(job_id: uuid.UUID, body: JobComplete, session: SessionDep,
                 x_device_credential: str | None = Header(None)):
    d = _device_from_credential(session, x_device_credential)
    j = session.execute(select(ExecutionJob).where(
        ExecutionJob.id == job_id,
        ExecutionJob.device_id == d.id)).scalar_one_or_none()
    if j is None:
        raise HTTPException(404, "Job not found")
    if j.status in ("completed", "failed"):
        if j.status == body.status:
            return _job_pub(j)
        raise HTTPException(409, f"Job already {j.status}")
    if j.status != "claimed":
        raise HTTPException(409, f"Job is {j.status}; claim it first")
    try:
        result = bounded_json(body.result, max_chars=8000)
    except ValueError as e:
        raise HTTPException(422, str(e))
    j.status = body.status; j.result = result; j.error = body.error
    j.completed_at = _now(); j.lease_expires_at = None
    d.last_seen_at = _now()
    session.add_all([j, d]); session.commit(); session.refresh(j)
    record_audit(session, d.user_id, "execution_job",
                 f"job {j.tool} {body.status} (device-reported)",
                 "success" if body.status == "completed" else "failed",
                 {"job_id": str(j.id)}, device_id=d.id)
    create_notification(session, d.user_id, "device",
                        f"Device job {body.status}: {j.tool}",
                        "Result reported by the paired device.",
                        device_id=d.id, ref_type="job", ref_id=j.id,
                        dedupe_key=f"job-{body.status}:{j.id}")
    return _job_pub(j)


@router.post("/handoffs", status_code=201)
def create_handoff(body: HandoffCreate, session: SessionDep,
                   current_user: CurrentUserDep):
    if body.source_platform == body.target_platform:
        raise HTTPException(422, "Handoff target must differ from source "
                                 "(web <-> android)")
    conversation_id = task_id = None
    if body.conversation_id:
        conv = session.execute(select(Conversation).where(
            Conversation.id == _uuid(body.conversation_id, "conversation_id"),
            Conversation.user_id == current_user.id)).scalar_one_or_none()
        if conv is None:
            raise HTTPException(404, "Conversation not found")
        conversation_id = conv.id
    if body.task_id:
        task = session.execute(select(AgentTask).where(
            AgentTask.id == _uuid(body.task_id, "task_id"),
            AgentTask.user_id == current_user.id)).scalar_one_or_none()
        if task is None:
            raise HTTPException(404, "Task not found")
        task_id = task.id
    if body.note and contains_secret(body.note):
        raise HTTPException(422, "Handoff note looks like it contains a "
                                 "secret; handoffs never carry credentials")
    code = new_handoff_code()
    rec = SessionHandoff(
        user_id=current_user.id, code_hash=hash_secret(code),
        source_platform=body.source_platform,
        target_platform=body.target_platform,
        source_session_id=getattr(current_user, "_session_id", None),
        conversation_id=conversation_id, task_id=task_id,
        context={"note": body.note} if body.note else None,
        status="pending",
        expires_at=_now() + timedelta(minutes=HANDOFF_TTL_MINUTES))
    session.add(rec); session.commit(); session.refresh(rec)
    record_audit(session, current_user.id, "handoff", "handoff_created",
                 "success", {"handoff_id": str(rec.id),
                             "from": body.source_platform,
                             "to": body.target_platform})
    return {"handoff_id": str(rec.id), "code": code,
            "expires_at": _aware(rec.expires_at),
            "source_platform": body.source_platform,
            "target_platform": body.target_platform,
            "note": "Shown once, single-use. It transfers a conversation/"
                    "task reference only -- never credentials."}


@router.get("/handoffs")
def list_handoffs(session: SessionDep, current_user: CurrentUserDep):
    rows = session.execute(select(SessionHandoff).where(
        SessionHandoff.user_id == current_user.id)
        .order_by(SessionHandoff.created_at.desc()).limit(50)).scalars().all()
    return [{"handoff_id": str(r.id), "status": r.status,
             "source_platform": r.source_platform,
             "target_platform": r.target_platform,
             "conversation_id": str(r.conversation_id) if r.conversation_id else None,
             "task_id": str(r.task_id) if r.task_id else None,
             "expires_at": _aware(r.expires_at),
             "redeemed_at": _aware(r.redeemed_at)} for r in rows]


@router.post("/handoffs/redeem")
def redeem_handoff(body: HandoffRedeem, request: Request, session: SessionDep,
                   current_user: CurrentUserDep):
    """Redeem on the target device's signed-in session. Single-use and
    owner-bound: another user's code is indistinguishable from unknown."""
    ip_hash = _check_attempt_limit(session, request, "handoff")
    rec = session.execute(select(SessionHandoff).where(
        SessionHandoff.code_hash == hash_secret(body.code),
        SessionHandoff.user_id == current_user.id)).scalar_one_or_none()
    if rec is None or rec.status != "pending":
        _record_failure(session, "handoff", ip_hash)
        raise HTTPException(404, "Handoff code not found or already used")
    if _aware(rec.expires_at) <= _now():
        rec.status = "expired"; session.add(rec); session.commit()
        _record_failure(session, "handoff", ip_hash)
        raise HTTPException(410, "Handoff code expired; create a new one")
    claimed = session.execute(update(SessionHandoff).where(
        SessionHandoff.id == rec.id, SessionHandoff.status == "pending")
        .values(status="redeemed", redeemed_at=_now(),
                redeemed_session_id=getattr(current_user, "_session_id", None)))
    session.commit()
    if claimed.rowcount != 1:
        _record_failure(session, "handoff", ip_hash)
        raise HTTPException(409, "Handoff code already used")
    session.refresh(rec)
    record_audit(session, current_user.id, "handoff", "handoff_redeemed",
                 "success", {"handoff_id": str(rec.id),
                             "to": rec.target_platform})
    return {"handoff_id": str(rec.id),
            "source_platform": rec.source_platform,
            "target_platform": rec.target_platform,
            "conversation_id": str(rec.conversation_id) if rec.conversation_id else None,
            "task_id": str(rec.task_id) if rec.task_id else None,
            "context": rec.context or {},
            "attached_to_session_id": str(rec.redeemed_session_id)
            if rec.redeemed_session_id else None,
            "note": "Context reference attached to this session; open the "
                    "conversation/task to continue. No credentials moved."}


@router.post("/handoffs/{handoff_id}/revoke")
def revoke_handoff(handoff_id: uuid.UUID, session: SessionDep,
                   current_user: CurrentUserDep):
    rec = session.execute(select(SessionHandoff).where(
        SessionHandoff.id == handoff_id,
        SessionHandoff.user_id == current_user.id)).scalar_one_or_none()
    if rec is None:
        raise HTTPException(404, "Handoff not found")
    if rec.status == "pending":
        rec.status = "revoked"; session.add(rec); session.commit()
    return {"handoff_id": str(rec.id), "status": rec.status}


@router.post("/jobs", status_code=201)
def create_job(body: ExecutionJobCreate, session: SessionDep,
               current_user: CurrentUserDep):
    from api.tools import TOOLS
    if body.tool not in TOOLS:
        raise HTTPException(403, "Tool not allowlisted")
    if current_user.execution_halted:
        raise HTTPException(423, "Emergency stop is active for this account")
    if body.idempotency_key:
        existing = session.execute(select(ExecutionJob).where(
            ExecutionJob.user_id == current_user.id,
            ExecutionJob.idempotency_key == body.idempotency_key)
        ).scalar_one_or_none()
        if existing is not None:
            return _job_pub(existing)
    risk = TOOLS[body.tool]
    device = None
    if body.target == "device":
        if not body.device_id:
            raise HTTPException(422, "device_id required for a device job")
        device = _get_device(session, current_user,
                             _uuid(body.device_id, "device_id"))
        if device.revoked_at is not None:
            raise HTTPException(409, "Device is revoked")
        if "execute_jobs" not in (device.permissions or []):
            raise HTTPException(403, "Device lacks the execute_jobs permission")
        if risk >= 3 and not body.confirmed:
            raise HTTPException(409, f"{body.tool} is risk {risk}: queueing "
                                     "it to a device needs confirmed=true "
                                     "from the owner")
    j = ExecutionJob(user_id=current_user.id,
                     device_id=device.id if device else None,
                     target=body.target, tool=body.tool,
                     arguments=body.arguments, risk_level=risk,
                     status="queued", idempotency_key=body.idempotency_key,
                     expires_at=_now() + timedelta(minutes=JOB_TTL_MINUTES))
    session.add(j); session.commit(); session.refresh(j)
    record_audit(session, current_user.id, "execution_job",
                 f"job {body.tool} queued ({body.target})", "success",
                 {"job_id": str(j.id)},
                 device_id=device.id if device else None)
    return _job_pub(j)


@router.get("/jobs")
def list_jobs(session: SessionDep, current_user: CurrentUserDep,
              limit: int = Query(50, ge=1, le=200)):
    rows = session.execute(select(ExecutionJob).where(
        ExecutionJob.user_id == current_user.id)
        .order_by(ExecutionJob.created_at.desc()).limit(limit)).scalars().all()
    return [_job_pub(j) for j in rows]


def _get_job(session, user, job_id):
    j = session.execute(select(ExecutionJob).where(
        ExecutionJob.id == job_id,
        ExecutionJob.user_id == user.id)).scalar_one_or_none()
    if j is None:
        raise HTTPException(404, "Job not found")
    return j


def _run_server_job(session, user, j):
    """Inline server worker: executes ONE queued server job through the
    Phase 1 policy/approval path. No background daemon in Phase 6 --
    this runs in-request and is labelled as such."""
    from api.tools import TOOLS, _args_hash, _run_tool
    if j.target != "server":
        raise HTTPException(409, "Device jobs are claimed by the device, "
                                 "not run on the server")
    if j.status in ("completed", "failed", "cancelled", "expired"):
        return j
    if _aware(j.expires_at) <= _now() and j.status == "queued":
        j.status = "expired"; session.add(j); session.commit(); return j
    decision = decide_tool(j.tool, TOOLS[j.tool],
                           execution_halted=bool(user.execution_halted))
    if decision.outcome in ("halted", "blocked"):
        j.status = "failed"; j.error = decision.reason
        j.completed_at = _now(); session.add(j); session.commit(); return j
    if j.approval_id:
        rec = session.get(ApprovalRequest, j.approval_id)
        if rec is None or rec.status == "pending":
            j.status = "awaiting_approval"; session.add(j); session.commit()
            return j
        if rec.status != "executed":
            j.status = "failed"; j.error = f"approval {rec.status}"
            j.completed_at = _now(); session.add(j); session.commit(); return j
        j.result = rec.result; j.status = "completed"
        j.completed_at = _now(); session.add(j); session.commit(); return j
    if decision.outcome == "approval_required":
        rec = ApprovalRequest(
            user_id=user.id, session_id=getattr(user, "_session_id", None),
            tool=j.tool, arguments=j.arguments or {},
            arguments_hash=_args_hash(j.arguments or {}),
            risk_level=TOOLS[j.tool], status="pending",
            expires_at=_now() + timedelta(minutes=10))
        session.add(rec); session.commit(); session.refresh(rec)
        j.approval_id = rec.id; j.status = "awaiting_approval"
        session.add(j); session.commit()
        create_notification(session, user.id, "approval_needed",
                            f"Approval needed: {j.tool}",
                            "A queued server job is waiting for your approval.",
                            ref_type="approval", ref_id=rec.id,
                            dedupe_key=f"approval-needed:{rec.id}")
        return j
    j.attempts += 1; j.status = "claimed"; j.claimed_at = _now()
    session.add(j); session.commit()
    try:
        out = _run_tool(j.tool, dict(j.arguments or {}), session, user)
        j.result = out; j.status = "completed"; j.error = None
    except HTTPException as e:
        j.status = "failed"; j.error = str(e.detail)
    j.completed_at = _now(); j.lease_expires_at = None
    session.add(j); session.commit(); session.refresh(j)
    create_notification(session, user.id,
                        "task_completed" if j.status == "completed"
                        else "task_failed",
                        f"Server job {j.status}: {j.tool}",
                        ref_type="job", ref_id=j.id,
                        dedupe_key=f"job-{j.status}:{j.id}")
    return j


@router.post("/jobs/worker/run-next")
def run_next_server_job(session: SessionDep, current_user: CurrentUserDep):
    """Honestly-labelled inline worker stub: runs the oldest queued
    server job in-request. No background daemon exists yet."""
    j = session.execute(select(ExecutionJob).where(
        ExecutionJob.user_id == current_user.id,
        ExecutionJob.target == "server",
        ExecutionJob.status == "queued")
        .order_by(ExecutionJob.created_at)).scalars().first()
    if j is None:
        return {"worker": "inline_server_worker_stub_no_background_daemon",
                "job": None}
    return {"worker": "inline_server_worker_stub_no_background_daemon",
            "job": _job_pub(_run_server_job(session, current_user, j))}


@router.get("/jobs/{job_id}")
def get_job(job_id: uuid.UUID, session: SessionDep,
            current_user: CurrentUserDep):
    return _job_pub(_get_job(session, current_user, job_id))


@router.post("/jobs/{job_id}/run-server")
def run_server_job(job_id: uuid.UUID, session: SessionDep,
                   current_user: CurrentUserDep):
    j = _get_job(session, current_user, job_id)
    return {"worker": "inline_server_worker_stub_no_background_daemon",
            "job": _job_pub(_run_server_job(session, current_user, j))}


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: uuid.UUID, session: SessionDep,
               current_user: CurrentUserDep):
    j = _get_job(session, current_user, job_id)
    if j.status in ("completed", "failed"):
        raise HTTPException(409, f"Job already {j.status}")
    j.status = "cancelled"; session.add(j); session.commit()
    return _job_pub(j)


@router.get("/{device_id}")
def get_device(device_id: uuid.UUID, session: SessionDep,
               current_user: CurrentUserDep):
    return _device_pub(_get_device(session, current_user, device_id))


@router.patch("/{device_id}")
def update_device(device_id: uuid.UUID, body: DeviceUpdate,
                  session: SessionDep, current_user: CurrentUserDep):
    d = _get_device(session, current_user, device_id)
    if body.device_name:
        d.device_name = body.device_name
    if body.trust_level:
        d.trust_level = body.trust_level
    if body.permissions is not None:
        try:
            d.permissions = valid_permissions(body.permissions)
        except ValueError as e:
            raise HTTPException(422, str(e))
    session.add(d); session.commit(); session.refresh(d)
    record_audit(session, current_user.id, "device", "device_updated",
                 "success", {"device_id": str(d.id),
                             "trust_level": d.trust_level,
                             "permissions": d.permissions}, device_id=d.id)
    return _device_pub(d)


@router.post("/{device_id}/revoke")
def revoke_device(device_id: uuid.UUID, session: SessionDep,
                  current_user: CurrentUserDep):
    d = _get_device(session, current_user, device_id)
    if d.revoked_at is None:
        d.revoked_at = _now(); d.device_status = "revoked"
        d.credential_hash = None
        for c in session.execute(select(DeviceCommand).where(
                DeviceCommand.device_id == d.id,
                DeviceCommand.status.in_(("queued", "dispatched")))).scalars().all():
            c.status = "cancelled"; session.add(c)
        session.add(d); session.commit(); session.refresh(d)
        record_audit(session, current_user.id, "device", "device_revoked",
                     "success", {"device_id": str(d.id)}, device_id=d.id)
    return _device_pub(d)


@router.post("/{device_id}/rotate-credential")
def rotate_credential(device_id: uuid.UUID, session: SessionDep,
                      current_user: CurrentUserDep):
    d = _get_device(session, current_user, device_id)
    credential = _issue_credential(session, d)
    d.device_status = "online"
    session.commit(); session.refresh(d)
    record_audit(session, current_user.id, "device",
                 "device_credential_rotated", "success",
                 {"device_id": str(d.id)}, device_id=d.id)
    return {"device": _device_pub(d), "device_credential": credential,
            "note": "Shown once; the previous credential no longer works."}


@router.post("/{device_id}/commands", status_code=201)
def queue_command(device_id: uuid.UUID, body: DeviceCommandCreate,
                  session: SessionDep, current_user: CurrentUserDep):
    d = _get_device(session, current_user, device_id)
    if body.command_type not in COMMAND_TYPES:
        raise HTTPException(403, "Command type not allowlisted. Allowed: "
                                 + ", ".join(sorted(COMMAND_TYPES)))
    risk, permission = COMMAND_TYPES[body.command_type]
    try:
        payload = validate_command_payload(body.command_type, body.payload)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if contains_secret(str(payload)):
        raise HTTPException(422, "Command payload looks like it contains "
                                 "a secret; refusing to queue it")
    if d.revoked_at is not None:
        raise HTTPException(409, "Device is revoked")
    if permission not in (d.permissions or []):
        raise HTTPException(403, f"Device lacks the {permission} permission")
    decision = decide_tool(body.command_type, risk,
                           execution_halted=bool(current_user.execution_halted))
    if decision.outcome == "halted":
        raise HTTPException(423, decision.reason)
    if decision.outcome == "approval_required" and not body.confirmed:
        raise HTTPException(409, f"{body.command_type} is risk {risk}: "
                                 "queueing needs confirmed=true from the owner")
    if body.idempotency_key:
        existing = session.execute(select(DeviceCommand).where(
            DeviceCommand.user_id == current_user.id,
            DeviceCommand.idempotency_key == body.idempotency_key)
        ).scalar_one_or_none()
        if existing is not None:
            if existing.device_id != d.id:
                raise HTTPException(409, "Idempotency key already used for "
                                         "another device")
            return _command_pub(existing)
    c = DeviceCommand(user_id=current_user.id, device_id=d.id,
                      command_type=body.command_type, payload=payload,
                      risk_level=risk, status="queued",
                      idempotency_key=body.idempotency_key,
                      expires_at=_now() + timedelta(minutes=body.ttl_minutes))
    session.add(c); session.commit(); session.refresh(c)
    record_audit(session, current_user.id, "device_command",
                 f"command {body.command_type} queued", "success",
                 {"command_id": str(c.id), "risk_level": risk},
                 device_id=d.id)
    return _command_pub(c)


@router.get("/{device_id}/commands")
def list_commands(device_id: uuid.UUID, session: SessionDep,
                  current_user: CurrentUserDep,
                  limit: int = Query(50, ge=1, le=200)):
    d = _get_device(session, current_user, device_id)
    _expire_commands(session, d.id)
    rows = session.execute(select(DeviceCommand).where(
        DeviceCommand.device_id == d.id)
        .order_by(DeviceCommand.created_at.desc()).limit(limit)).scalars().all()
    return [_command_pub(c) for c in rows]


@router.post("/commands/{command_id}/cancel")
def cancel_command(command_id: uuid.UUID, session: SessionDep,
                   current_user: CurrentUserDep):
    c = session.execute(select(DeviceCommand).where(
        DeviceCommand.id == command_id,
        DeviceCommand.user_id == current_user.id)).scalar_one_or_none()
    if c is None:
        raise HTTPException(404, "Command not found")
    if c.status in ("completed", "failed"):
        raise HTTPException(409, f"Command already {c.status}")
    c.status = "cancelled"; session.add(c); session.commit()
    return _command_pub(c)
