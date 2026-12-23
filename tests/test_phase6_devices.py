"""Phase 6 device ecosystem tests: pairing expiry/reuse/rate-limit,
credential auth/revocation, command allowlist/policy/halt, ack
idempotency, handoff single-use, isolation 404, notifications,
execution jobs (server policy/approval + device claim), and the two
Phase 5 audit regressions."""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone

import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _pair(client, token, permissions=None, platform="android",
          name="Galaxy A32", fingerprint="install-uuid-1234"):
    body = {"platform": platform}
    if permissions is not None:
        body["permissions"] = permissions
    r = client.post("/api/v1/devices/pairing-codes", headers=_h(token),
                    json=body)
    assert r.status_code == 201, r.text
    code = r.json()["code"]
    r = client.post("/api/v1/devices/pairing/redeem", json={
        "code": code, "device_name": name, "platform": platform,
        "fingerprint": fingerprint})
    assert r.status_code == 201, r.text
    return code, r.json()


def _cred(credential):
    return {"X-Device-Credential": credential}


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    from core.config import settings
    monkeypatch.setattr(settings, "authorized_root", str(tmp_path))
    return tmp_path


def test_pairing_flow_credential_heartbeat_and_hash_only(client, two_users,
                                                         db_session):
    t = two_users["user1_token"]
    code, paired = _pair(client, t)
    device, credential = paired["device"], paired["device_credential"]
    assert device["paired"] is True and device["trust_level"] == "paired"
    assert device["permissions"] == ["notify", "status", "sync"]
    assert credential.startswith("aegis_dev_")
    # Only hashes at rest: raw code/credential/fingerprint nowhere in DB.
    from db.models import Device, PairingCode
    row = db_session.get(Device, uuid.UUID(device["id"]))
    assert row.credential_hash == hashlib.sha256(credential.encode()).hexdigest()
    assert credential not in str(row.__dict__)
    assert "install-uuid-1234" not in str(row.__dict__)
    assert row.fingerprint_hash and len(row.fingerprint_hash) == 64
    assert device["fingerprint_hash_prefix"] == row.fingerprint_hash[:12]
    pc = db_session.query(PairingCode).one()
    assert code.replace("-", "") not in pc.code_hash
    assert pc.status == "redeemed"
    # Credential auth + heartbeat updates last-seen/app/battery.
    r = client.get("/api/v1/devices/me", headers=_cred(credential))
    assert r.status_code == 200 and r.json()["id"] == device["id"]
    r = client.post("/api/v1/devices/me/heartbeat", headers=_cred(credential),
                    json={"app_version": "0.4.0", "battery_percent": 87})
    assert r.status_code == 200
    assert r.json()["battery_percent"] == 87 and r.json()["online"] is True
    assert client.get("/api/v1/devices/me",
                      headers=_cred("aegis_dev_wrong")).status_code == 401
    assert client.get("/api/v1/devices/me").status_code == 401
    # Pairing created a notification for the owner.
    notes = client.get("/api/v1/notifications", headers=_h(t)).json()
    assert notes["unread_count"] == 1
    assert notes["notifications"][0]["kind"] == "device"


def test_pairing_reuse_expiry_platform_and_permission_ceiling(
        client, two_users, db_session):
    t = two_users["user1_token"]
    code, _ = _pair(client, t)
    # Single-use: replaying the same code fails.
    r = client.post("/api/v1/devices/pairing/redeem", json={
        "code": code, "device_name": "Second", "platform": "android",
        "fingerprint": "other-install-99"})
    assert r.status_code == 404
    # Expired code: 410.
    r = client.post("/api/v1/devices/pairing-codes", headers=_h(t),
                    json={"platform": "android"})
    exp_code = r.json()["code"]
    from db.models import PairingCode
    from core.devices import code_hash
    rec = db_session.query(PairingCode).filter_by(
        code_hash=code_hash(exp_code)).one()
    rec.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    r = client.post("/api/v1/devices/pairing/redeem", json={
        "code": exp_code, "device_name": "Late", "platform": "android"})
    assert r.status_code == 410
    # Platform pinned + permission ceiling enforced.
    r = client.post("/api/v1/devices/pairing-codes", headers=_h(t),
                    json={"platform": "android",
                          "permissions": ["notify"]})
    c2 = r.json()["code"]
    r = client.post("/api/v1/devices/pairing/redeem", json={
        "code": c2, "device_name": "Web", "platform": "web"})
    assert r.status_code == 422
    r = client.post("/api/v1/devices/pairing/redeem", json={
        "code": c2, "device_name": "Phone", "platform": "android",
        "permissions": ["notify", "execute_jobs"]})
    assert r.status_code == 403
    # Windows is excluded, honestly rejected at schema level.
    r = client.post("/api/v1/devices/register", headers=_h(t), json={
        "device_name": "PC", "platform": "windows"})
    assert r.status_code == 422


def test_register_idempotent_by_fingerprint_and_isolation(client, two_users):
    t, other = two_users["user1_token"], two_users["user2_token"]
    body = {"device_name": "Web PWA", "platform": "web",
            "fingerprint_hash": "a" * 64}
    a = client.post("/api/v1/devices/register", headers=_h(t),
                    json=body).json()
    b = client.post("/api/v1/devices/register", headers=_h(t),
                    json=body).json()
    assert a["id"] == b["id"]  # no duplicate row per tap
    assert len(client.get("/api/v1/devices/", headers=_h(t)).json()) == 1
    assert client.get("/api/v1/devices/", headers=_h(other)).json() == []
    base = f"/api/v1/devices/{a['id']}"
    assert client.get(base, headers=_h(other)).status_code == 404
    assert client.patch(base, headers=_h(other),
                        json={"trust_level": "trusted"}).status_code == 404
    assert client.post(base + "/revoke", headers=_h(other)).status_code == 404
    assert client.post(base + "/commands", headers=_h(other),
                       json={"command_type": "get_status"}).status_code == 404
    r = client.patch(base, headers=_h(t), json={"trust_level": "trusted"})
    assert r.json()["trust_level"] == "trusted"


def test_revocation_and_credential_rotation(client, two_users):
    t = two_users["user1_token"]
    _, paired = _pair(client, t)
    device, credential = paired["device"], paired["device_credential"]
    # Rotate: old credential dies, new one works.
    r = client.post(f"/api/v1/devices/{device['id']}/rotate-credential",
                    headers=_h(t))
    new_credential = r.json()["device_credential"]
    assert new_credential != credential
    assert client.get("/api/v1/devices/me",
                      headers=_cred(credential)).status_code == 401
    assert client.get("/api/v1/devices/me",
                      headers=_cred(new_credential)).status_code == 200
    # Queue a command, then revoke: credential dies, command cancelled.
    cmd = client.post(f"/api/v1/devices/{device['id']}/commands",
                      headers=_h(t),
                      json={"command_type": "notify",
                            "payload": {"title": "Hi"}}).json()
    r = client.post(f"/api/v1/devices/{device['id']}/revoke", headers=_h(t))
    assert r.json()["device_status"] == "revoked"
    assert client.post("/api/v1/devices/me/heartbeat",
                       headers=_cred(new_credential),
                       json={}).status_code == 401
    cmds = client.get(f"/api/v1/devices/{device['id']}/commands",
                      headers=_h(t)).json()
    assert cmds[0]["id"] == cmd["id"] and cmds[0]["status"] == "cancelled"
    # Queueing to a revoked device is refused.
    assert client.post(f"/api/v1/devices/{device['id']}/commands",
                       headers=_h(t),
                       json={"command_type": "get_status"}).status_code == 409


def test_command_allowlist_policy_poll_ack_idempotency(client, two_users,
                                                       db_session):
    t = two_users["user1_token"]
    _, paired = _pair(client, t, permissions=["notify", "status", "sync",
                                              "open_app"])
    device, credential = paired["device"], paired["device_credential"]
    base = f"/api/v1/devices/{device['id']}/commands"
    # No shell / accessibility / arbitrary commands, ever.
    for bad in ("shell", "run_command", "accessibility_click", "install_app"):
        r = client.post(base, headers=_h(t), json={"command_type": bad})
        assert r.status_code == 403, bad
    # Payload validation: unknown keys, non-allowlisted app.
    assert client.post(base, headers=_h(t), json={
        "command_type": "notify",
        "payload": {"title": "x", "url": "https://evil.example"}}
    ).status_code == 422
    assert client.post(base, headers=_h(t), json={
        "command_type": "open_app", "payload": {"application": "banking"},
        "confirmed": True}).status_code == 422
    # Risk-3 open_app needs explicit owner confirmation.
    assert client.post(base, headers=_h(t), json={
        "command_type": "open_app",
        "payload": {"application": "camera"}}).status_code == 409
    r = client.post(base, headers=_h(t), json={
        "command_type": "open_app", "payload": {"application": "camera"},
        "confirmed": True, "idempotency_key": "cmd-1"})
    assert r.status_code == 201 and r.json()["risk_level"] == 3
    # Idempotent queue: same key returns the same command.
    r2 = client.post(base, headers=_h(t), json={
        "command_type": "open_app", "payload": {"application": "camera"},
        "confirmed": True, "idempotency_key": "cmd-1"})
    assert r2.json()["id"] == r.json()["id"]
    cmd_id = r.json()["id"]
    # Poll dispatches once; second poll is empty.
    poll = client.get("/api/v1/devices/me/commands",
                      headers=_cred(credential)).json()
    assert [c["id"] for c in poll["commands"]] == [cmd_id]
    assert poll["commands"][0]["status"] == "dispatched"
    assert client.get("/api/v1/devices/me/commands",
                      headers=_cred(credential)).json()["commands"] == []
    # Ack idempotency: same terminal ack replays, conflicting is 409.
    ack = client.post(f"/api/v1/devices/me/commands/{cmd_id}/ack",
                      headers=_cred(credential),
                      json={"status": "completed",
                            "result": {"opened": "camera"}})
    assert ack.status_code == 200 and ack.json()["status"] == "completed"
    again = client.post(f"/api/v1/devices/me/commands/{cmd_id}/ack",
                        headers=_cred(credential),
                        json={"status": "completed"})
    assert again.status_code == 200
    assert again.json()["acked_at"] == ack.json()["acked_at"]
    assert client.post(f"/api/v1/devices/me/commands/{cmd_id}/ack",
                       headers=_cred(credential),
                       json={"status": "failed"}).status_code == 409
    # Expired queued command never dispatches.
    exp = client.post(base, headers=_h(t),
                      json={"command_type": "get_status",
                            "ttl_minutes": 1}).json()
    from db.models import DeviceCommand
    row = db_session.get(DeviceCommand, uuid.UUID(exp["id"]))
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    poll = client.get("/api/v1/devices/me/commands",
                      headers=_cred(credential)).json()
    assert poll["commands"] == []
    cmds = client.get(base, headers=_h(t)).json()
    assert {c["id"]: c["status"] for c in cmds}[exp["id"]] == "expired"


def test_command_permission_and_emergency_stop_blocks_dispatch(
        client, two_users):
    t = two_users["user1_token"]
    _, paired = _pair(client, t, permissions=["status"])
    device, credential = paired["device"], paired["device_credential"]
    base = f"/api/v1/devices/{device['id']}/commands"
    # Device lacks notify permission.
    assert client.post(base, headers=_h(t), json={
        "command_type": "notify",
        "payload": {"title": "Hi"}}).status_code == 403
    cmd = client.post(base, headers=_h(t),
                      json={"command_type": "get_status"}).json()
    # Emergency stop: queueing refused and dispatch blocked.
    client.post("/api/v1/tools/emergency-stop", headers=_h(t))
    assert client.post(base, headers=_h(t),
                       json={"command_type": "get_status"}).status_code == 423
    poll = client.get("/api/v1/devices/me/commands",
                      headers=_cred(credential)).json()
    assert poll == {"halted": True, "commands": [],
                    "note": "Emergency stop is active; dispatch blocked."}
    client.post("/api/v1/tools/emergency-stop/resume", headers=_h(t))
    poll = client.get("/api/v1/devices/me/commands",
                      headers=_cred(credential)).json()
    assert [c["id"] for c in poll["commands"]] == [cmd["id"]]


def test_handoff_single_use_isolation_and_no_credentials(client, two_users):
    t, other = two_users["user1_token"], two_users["user2_token"]
    conv = client.post("/api/v1/assistant/chat", headers=_h(t),
                       json={"content": "hello aegis"}).json()
    r = client.post("/api/v1/devices/handoffs", headers=_h(t), json={
        "source_platform": "web", "target_platform": "android",
        "conversation_id": conv["id"], "note": "continue on phone"})
    assert r.status_code == 201, r.text
    code = r.json()["code"]
    # Another user cannot redeem (404, indistinguishable from unknown).
    assert client.post("/api/v1/devices/handoffs/redeem", headers=_h(other),
                       json={"code": code}).status_code == 404
    # Owner redeems on the phone session: context reference only.
    r = client.post("/api/v1/devices/handoffs/redeem", headers=_h(t),
                    json={"code": code})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["conversation_id"] == conv["id"]
    assert out["context"] == {"note": "continue on phone"}
    assert "credential" not in str(out).lower() or \
        "no credentials" in out["note"].lower()
    assert out["attached_to_session_id"]
    # Single-use.
    assert client.post("/api/v1/devices/handoffs/redeem", headers=_h(t),
                       json={"code": code}).status_code == 404
    # Same-platform and secret-note handoffs refused; unknown conv 404.
    assert client.post("/api/v1/devices/handoffs", headers=_h(t), json={
        "source_platform": "web", "target_platform": "web"}).status_code == 422
    assert client.post("/api/v1/devices/handoffs", headers=_h(t), json={
        "source_platform": "android", "target_platform": "web",
        "note": 'api_key = "supersecretvalue123"'}).status_code == 422
    assert client.post("/api/v1/devices/handoffs", headers=_h(t), json={
        "source_platform": "web", "target_platform": "android",
        "conversation_id": conv["id"]}, ).status_code == 201
    assert client.post("/api/v1/devices/handoffs", headers=_h(other), json={
        "source_platform": "web", "target_platform": "android",
        "conversation_id": conv["id"]}).status_code == 404


def test_notifications_read_unread_isolation_and_task_hook(client, two_users):
    t, other = two_users["user1_token"], two_users["user2_token"]
    # Task completion hook creates exactly one notification.
    task = client.post("/api/v1/agent/tasks", headers=_h(t), json={
        "title": "status check",
        "steps": [{"tool_name": "get_system_status"}]}).json()
    client.post(f"/api/v1/agent/tasks/{task['id']}/run", headers=_h(t))
    notes = client.get("/api/v1/notifications", headers=_h(t)).json()
    kinds = [n["kind"] for n in notes["notifications"]]
    assert kinds == ["task_completed"] and notes["unread_count"] == 1
    nid = notes["notifications"][0]["id"]
    assert client.post(f"/api/v1/notifications/{nid}/read",
                       headers=_h(other)).status_code == 404
    assert client.get("/api/v1/notifications",
                      headers=_h(other)).json()["unread_count"] == 0
    r = client.post(f"/api/v1/notifications/{nid}/read", headers=_h(t))
    assert r.json()["read"] is True
    # Re-reading is idempotent; unread filter + read-all work.
    assert client.post(f"/api/v1/notifications/{nid}/read",
                       headers=_h(t)).status_code == 200
    client.post("/api/v1/notifications", headers=_h(t),
                json={"title": "Manual note"})
    unread = client.get("/api/v1/notifications?unread_only=true",
                        headers=_h(t)).json()
    assert unread["unread_count"] == 1
    assert len(unread["notifications"]) == 1
    assert client.post("/api/v1/notifications/read-all",
                       headers=_h(t)).json() == {"marked_read": 1}
    # Approval-needed hook from the tools path.
    r = client.post("/api/v1/tools/execute", headers=_h(t), json={
        "tool": "create_text_document",
        "arguments": {"filename": "x.txt", "content": "hi"}})
    assert r.json()["status"] == "approval_required"
    kinds = [n["kind"] for n in client.get(
        "/api/v1/notifications", headers=_h(t)).json()["notifications"]]
    assert "approval_needed" in kinds


def test_execution_jobs_server_policy_approval_and_device_claim(
        client, two_users, sandbox):
    t, other = two_users["user1_token"], two_users["user2_token"]
    # Server job, low risk: inline worker executes via policy path.
    job = client.post("/api/v1/devices/jobs", headers=_h(t), json={
        "tool": "get_system_status", "target": "server",
        "idempotency_key": "job-1"}).json()
    assert job["status"] == "queued"
    dup = client.post("/api/v1/devices/jobs", headers=_h(t), json={
        "tool": "get_system_status", "target": "server",
        "idempotency_key": "job-1"}).json()
    assert dup["id"] == job["id"]
    out = client.post("/api/v1/devices/jobs/worker/run-next",
                      headers=_h(t)).json()
    assert "stub" in out["worker"]  # honestly labelled, no fake daemon
    assert out["job"]["status"] == "completed"
    assert out["job"]["result"]["result"]["status"] == "operational"
    assert out["job"]["result_provenance"] == "server-executed"
    assert client.get(f"/api/v1/devices/jobs/{job['id']}",
                      headers=_h(other)).status_code == 404
    # Server job, risk 3: approval gate, executed once via approvals.
    job2 = client.post("/api/v1/devices/jobs", headers=_h(t), json={
        "tool": "create_text_document", "target": "server",
        "arguments": {"filename": "job.txt", "content": "from job"}}).json()
    out = client.post(f"/api/v1/devices/jobs/{job2['id']}/run-server",
                      headers=_h(t)).json()["job"]
    assert out["status"] == "awaiting_approval" and out["approval_id"]
    assert not list(sandbox.rglob("job.txt"))  # not executed yet
    client.post(f"/api/v1/tools/approvals/{out['approval_id']}/approve",
                headers=_h(t))
    out = client.post(f"/api/v1/devices/jobs/{job2['id']}/run-server",
                      headers=_h(t)).json()["job"]
    assert out["status"] == "completed" and out["result"] is not None
    assert len(list(sandbox.rglob("job.txt"))) == 1  # executed exactly once
    # Non-allowlisted tool refused.
    assert client.post("/api/v1/devices/jobs", headers=_h(t), json={
        "tool": "shell", "target": "server"}).status_code == 403
    # Device job: needs execute_jobs permission + claim + complete.
    _, paired = _pair(client, t, permissions=["status", "execute_jobs"])
    device, credential = paired["device"], paired["device_credential"]
    djob = client.post("/api/v1/devices/jobs", headers=_h(t), json={
        "tool": "get_device_information", "target": "device",
        "device_id": device["id"]}).json()
    assert djob["result_provenance"] == "device-reported"
    claim = client.post("/api/v1/devices/me/jobs/claim",
                        headers=_cred(credential)).json()
    assert claim["job"]["id"] == djob["id"]
    assert claim["job"]["status"] == "claimed"
    # Live lease: a second claim gets nothing.
    assert client.post("/api/v1/devices/me/jobs/claim",
                       headers=_cred(credential)).json()["job"] is None
    done = client.post(f"/api/v1/devices/me/jobs/{djob['id']}/complete",
                       headers=_cred(credential),
                       json={"status": "completed",
                             "result": {"model": "Galaxy A32"}})
    assert done.json()["status"] == "completed"
    replay = client.post(f"/api/v1/devices/me/jobs/{djob['id']}/complete",
                         headers=_cred(credential),
                         json={"status": "completed"})
    assert replay.status_code == 200  # idempotent
    # Device without execute_jobs cannot claim; halt blocks claim.
    _, paired2 = _pair(client, t, permissions=["status"],
                       fingerprint="second-install-7", name="Web")
    assert client.post("/api/v1/devices/me/jobs/claim",
                       headers=_cred(paired2["device_credential"])
                       ).status_code == 403
    client.post("/api/v1/tools/emergency-stop", headers=_h(t))
    assert client.post("/api/v1/devices/jobs", headers=_h(t), json={
        "tool": "get_system_status", "target": "server"}).status_code == 423
    claim = client.post("/api/v1/devices/me/jobs/claim",
                        headers=_cred(credential)).json()
    assert claim["halted"] is True and claim["job"] is None


def test_pairing_attempt_rate_limit(client, two_users):
    t = two_users["user1_token"]
    for i in range(10):
        r = client.post("/api/v1/devices/pairing/redeem", json={
            "code": f"WRONG-{i:04d}", "device_name": "Attacker",
            "platform": "android"})
        assert r.status_code == 404
    r = client.post("/api/v1/devices/pairing/redeem", json={
        "code": "WRONG-9999", "device_name": "Attacker",
        "platform": "android"})
    assert r.status_code == 429


def test_phase5_audit_regressions(client, two_users):
    """Phase 5 flaws found in Phase 6 audit: (1) secret in memory tags/
    source/graph attributes was stored+exported; (2) outcome/from-task
    replay inflated the ledger."""
    t = two_users["user1_token"]
    secret = "sk-" + "A" * 32
    r = client.post("/api/v1/memory/memories", headers=_h(t), json={
        "content": "harmless note", "tags": [secret]})
    assert r.status_code == 422 and secret not in r.text
    r = client.post("/api/v1/memory/memories", headers=_h(t), json={
        "content": "harmless note", "source": f"key {secret}"})
    assert r.status_code == 422
    r = client.post("/api/v1/memory/graph/entities", headers=_h(t), json={
        "entity_type": "service", "name": "svc",
        "attributes": {"note": secret}})
    assert r.status_code == 422
    assert client.get("/api/v1/memory/memories", headers=_h(t)).json() == []
    # Outcome from-task is idempotent.
    task = client.post("/api/v1/agent/tasks", headers=_h(t), json={
        "title": "outcome task",
        "steps": [{"tool_name": "get_system_status"}]}).json()
    client.post(f"/api/v1/agent/tasks/{task['id']}/run", headers=_h(t))
    a = client.post(f"/api/v1/memory/outcomes/from-task/{task['id']}",
                    headers=_h(t))
    b = client.post(f"/api/v1/memory/outcomes/from-task/{task['id']}",
                    headers=_h(t))
    assert a.status_code == b.status_code == 201
    assert a.json()["id"] == b.json()["id"]
    stats = client.get("/api/v1/memory/outcomes/stats", headers=_h(t)).json()
    assert stats["total_records"] == 1
