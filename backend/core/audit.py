"""Tamper-evident audit chain (Phase 1).

Each event hashes the previous event's hash plus its own canonical
content, so editing or deleting a historical row breaks verification
of every later event. This is tamper-EVIDENT, not tamper-proof: an
attacker with DB write access could recompute the whole chain, which
is why external anchoring remains a Phase 8 item.
"""
import hashlib
import json

from sqlalchemy import select

from db.models import AuditEvent

GENESIS = "0" * 64


def _canonical(user_id, event_type, action, result, metadata) -> str:
    return json.dumps(
        {
            "user_id": str(user_id) if user_id else None,
            "event_type": event_type,
            "action": action,
            "result": result,
            "metadata": metadata or {},
        },
        sort_keys=True,
        default=str,
    )


def compute_hash(prev_hash: str, user_id, event_type, action, result, metadata) -> str:
    payload = prev_hash + "|" + _canonical(user_id, event_type, action, result, metadata)
    return hashlib.sha256(payload.encode()).hexdigest()


def record_audit(session, user_id, event_type, action, result, metadata=None,
                 device_id=None, task_id=None, commit=True) -> AuditEvent:
    last = session.execute(
        select(AuditEvent).where(AuditEvent.event_hash.isnot(None))
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
    ).scalars().first()
    prev = last.event_hash if last else GENESIS
    ev = AuditEvent(
        user_id=user_id, device_id=device_id, task_id=task_id,
        event_type=event_type, action=action, result=result,
        metadata=metadata or {}, prev_hash=prev,
        event_hash=compute_hash(prev, user_id, event_type, action, result, metadata),
    )
    session.add(ev)
    if commit:
        session.commit()
    return ev


def verify_chain(session) -> dict:
    """Walk prev_hash links from genesis (timestamp order is not trusted)."""
    rows = session.execute(
        select(AuditEvent).where(AuditEvent.event_hash.isnot(None))
    ).scalars().all()
    by_prev = {}
    for ev in rows:
        if ev.prev_hash in by_prev:  # forked chain = tampering or race
            return {"valid": False, "checked": len(rows),
                    "broken_event_id": str(ev.id)}
        by_prev[ev.prev_hash] = ev
    prev, seen = GENESIS, 0
    while prev in by_prev:
        ev = by_prev[prev]
        expected = compute_hash(prev, ev.user_id, ev.event_type, ev.action,
                                ev.result, ev.metadata)
        if ev.event_hash != expected:
            return {"valid": False, "checked": len(rows),
                    "broken_event_id": str(ev.id)}
        prev, seen = ev.event_hash, seen + 1
    if seen != len(rows):  # orphaned rows not reachable from genesis
        return {"valid": False, "checked": len(rows), "broken_event_id": None}
    return {"valid": True, "checked": len(rows), "broken_event_id": None}
