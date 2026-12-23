"""Phase 7: specialists/coordination, MCP/A2A, Sentinel full,
Simulation Lab, voice parser, proactive checks. No network fetches:
external MCP health checks are never invoked here."""
import pytest


def _h(t):
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    from core.config import settings
    monkeypatch.setattr(settings, "authorized_root", str(tmp_path))
    return tmp_path


def _task(client, t, steps, title="Phase7 task"):
    r = client.post("/api/v1/agent/tasks", headers=_h(t),
                    json={"title": title, "steps": steps})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _project(client, t, files):
    r = client.post("/api/v1/engineering/projects", headers=_h(t),
                    json={"name": "P7", "description": "fixture"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    r = client.post(f"/api/v1/engineering/projects/{pid}/files", headers=_h(t),
                    json={"files": files})
    assert r.status_code == 200, r.text
    return pid


def test_specialist_registry_scope_and_disable(client, two_users, sandbox):
    t = two_users["user1_token"]
    specs = client.get("/api/v1/agents", headers=_h(t)).json()["specialists"]
    keys = {s["key"] for s in specs}
    assert keys == {"architecture", "backend", "frontend", "database",
                    "security", "qa", "devops", "docs", "performance",
                    "research"}
    for s in specs:  # scope is a subset of the allowlist, least privilege
        assert "open_application" not in s["permission_scope"]
        assert s["capabilities"] and s["budget"]["max_steps"] > 0
        assert s["model_policy"]["routing"] == "phase2_gateway"
    # Permission-scope enforcement: security cannot write documents,
    # and the block happens before any approval record is created.
    r = client.post("/api/v1/agents/security/execute", headers=_h(t), json={
        "tool": "create_text_document",
        "arguments": {"filename": "x.md", "content": "hi"}})
    assert r.status_code == 403 and "permission scope" in r.text
    assert client.get("/api/v1/tools/approvals", headers=_h(t)).json() == {
        "approvals": []}
    # In-scope high-risk tool still needs approval (scope != approval).
    r = client.post("/api/v1/agents/docs/execute", headers=_h(t), json={
        "tool": "create_text_document",
        "arguments": {"filename": "x.md", "content": "hi"}})
    assert r.status_code == 200 and r.json()["status"] == "approval_required"
    assert r.json()["executed"] is False
    # Owner disable + budget shrink (never widen).
    r = client.patch("/api/v1/agents/docs", headers=_h(t),
                     json={"enabled": False, "budget_steps": 50})
    assert r.json()["enabled"] is False
    assert r.json()["budget"]["max_steps"] == 10  # capped at definition
    r = client.post("/api/v1/agents/docs/execute", headers=_h(t), json={
        "tool": "get_system_status", "arguments": {}})
    assert r.status_code == 403


def test_assignment_conflicts_coordination_and_verifier_separation(
        client, two_users, sandbox):
    t = two_users["user1_token"]
    tid = _task(client, t, [
        {"tool_name": "read_project_metadata",
         "input_data": {"path": "src/api.py", "title": "backend api endpoint"}},
        {"tool_name": "create_text_document",
         "input_data": {"filename": "src/api.py", "content": "docs write"}},
        {"tool_name": "get_system_status",
         "input_data": {"title": "security audit sentinel"}},
    ])
    # Delegation cap: bounded, no unbounded chains.
    r = client.post(f"/api/v1/agents/tasks/{tid}/coordinate", headers=_h(t),
                    json={"max_delegations": 2})
    assert r.status_code == 422
    r = client.post(f"/api/v1/agents/tasks/{tid}/coordinate", headers=_h(t),
                    json={"max_delegations": 10})
    assert r.status_code == 200, r.text
    d = r.json()
    agents = [a["agent"] for a in d["assignments"]]
    assert agents[0] == "backend" and agents[2] == "security"
    assert d["reconciliation"]["conflicts"], "same-target conflict expected"
    assert d["reconciliation"]["verifier"] not in \
        d["reconciliation"]["executors"]
    assert d["reconciliation"]["verifier_separation"] is True
    assert [x["sequence"] for x in d["delegations"]] == [1, 2, 3]
    assert all(run["steps_used"] <= run["budget_steps"] or
               run["status"] == "blocked" for run in d["runs"])
    # Verifier separation enforced on the run record too.
    run = d["runs"][0]
    r = client.post(f"/api/v1/agents/runs/{run['id']}/verify", headers=_h(t),
                    json={"verifier_agent": run["agent_key"]})
    assert r.status_code == 422 and "independent" in r.text
    other = "qa" if run["agent_key"] != "qa" else "security"
    r = client.post(f"/api/v1/agents/runs/{run['id']}/verify", headers=_h(t),
                    json={"verifier_agent": other})
    assert r.status_code == 200 and r.json()["role"] == "verifier"
    # Emergency stop honoured by coordination.
    client.post("/api/v1/tools/emergency-stop", headers=_h(t))
    try:
        assert client.post(f"/api/v1/agents/tasks/{tid}/coordinate",
                           headers=_h(t), json={}).status_code == 423
    finally:
        client.post("/api/v1/tools/emergency-stop/resume", headers=_h(t))
    # Cross-user isolation.
    other_t = two_users["user2_token"]
    assert client.post(f"/api/v1/agents/tasks/{tid}/coordinate",
                       headers=_h(other_t), json={}).status_code == 404


def test_mcp_manifest_policy_bypass_blocked_and_ssrf_guard(
        client, two_users, sandbox):
    t = two_users["user1_token"]
    manifest = client.get("/api/v1/mcp/tools", headers=_h(t)).json()["tools"]
    assert {m["name"] for m in manifest} >= {"get_system_status",
                                             "create_text_document"}
    doc = next(m for m in manifest if m["name"] == "create_text_document")
    assert doc["inputSchema"]["required"] == ["filename", "content"]
    assert doc["annotations"]["approval_required"] is True
    # Bypass attempt: client-supplied approved/risk flags are ignored.
    r = client.post("/api/v1/mcp/call", headers=_h(t), json={
        "name": "create_text_document", "approved": True, "risk_level": 0,
        "arguments": {"filename": "mcp.md", "content": "x",
                      "approved": True, "bypass": True}})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approval_required"
    assert r.json()["executed"] is False and r.json()["policy_routed"] is True
    assert client.post("/api/v1/mcp/call", headers=_h(t), json={
        "name": "shell", "arguments": {}}).status_code == 403
    # SSRF guards at registration (no fetching in tests).
    for bad in ("http://example.com/mcp", "https://127.0.0.1/mcp",
                "https://10.0.0.5/mcp", "https://[::1]/mcp",
                "https://localhost/mcp", "https://svc.internal/mcp",
                "https://user:pass@example.com/mcp",
                "https://example.com:22/mcp"):
        r = client.post("/api/v1/mcp/servers", headers=_h(t),
                        json={"name": "bad", "url": bad})
        assert r.status_code == 422, (bad, r.text)
    r = client.post("/api/v1/mcp/servers", headers=_h(t),
                    json={"name": "ext", "url": "https://mcp.example.com/sse"})
    assert r.status_code == 201 and r.json()["status"] == "unknown"
    info = client.get("/api/v1/mcp/server-info", headers=_h(t)).json()
    assert info["policy_routed"] is True


def test_a2a_card_and_delegation_approval_gate(client, two_users):
    t = two_users["user1_token"]
    card = client.get("/api/v1/a2a/agent-card", headers=_h(t)).json()
    assert card["federation_status"] == "planned_partial"
    assert card["capabilities"]["external_execution"] is False
    assert "secret" not in str(card).lower().replace("no secrets", "")
    assert {s["id"] for s in card["skills"]} >= {"backend", "security"}
    r = client.post("/api/v1/a2a/delegations", headers=_h(t), json={
        "from_agent": "external-agent", "capability": "backend",
        "summary": "Review an API design"})
    assert r.status_code == 201 and r.json()["status"] == "pending_approval"
    rid = r.json()["id"]
    r = client.post(f"/api/v1/a2a/delegations/{rid}/approve", headers=_h(t))
    assert r.json()["status"] == "accepted_not_executed"
    assert client.post(f"/api/v1/a2a/delegations/{rid}/approve",
                       headers=_h(t)).status_code == 409
    assert client.post("/api/v1/a2a/delegations", headers=_h(t), json={
        "from_agent": "x", "capability": "teleport",
        "summary": "y"}).status_code == 422


FILES7 = [
    {"path": "app.py", "content": "import requests\nx = eval('1')\n"},
    {"path": "requirements.txt", "content": "requests\nfastapi==0.168.4\n"},
    {"path": "Dockerfile", "content": "FROM python\nRUN pip install x\n"},
    {"path": "docker-compose.yml",
     "content": "services:\n  web:\n    privileged: true\n"
                "    volumes:\n      - /var/run/docker.sock:/var/run/docker.sock\n"},
    {"path": "main.tf", "content": 'cidr_blocks = ["0.0.0.0/0"]\n'},
]


def test_sentinel_full_lifecycle_and_rescan_diff(client, two_users, sandbox):
    t = two_users["user1_token"]
    pid = _project(client, t, FILES7)
    r = client.post(f"/api/v1/sentinel/projects/{pid}/rescan", headers=_h(t),
                    json={"profile": "full"})
    assert r.status_code == 200, r.text
    findings = client.get(f"/api/v1/engineering/projects/{pid}/findings",
                          headers=_h(t)).json()
    rules = {f["rule"] for f in findings}
    assert {"eval_call", "unpinned_dependency", "unpinned_base_image",
            "container_root_user", "compose_privileged",
            "compose_docker_sock", "iac_open_ingress"} <= rules
    sca = next(f for f in findings if f["kind"] == "sca")
    assert "unknown" in sca["message"] and "CVE" in sca["message"]
    assert "CVE-" not in sca["message"]  # no fake CVE id
    # Lifecycle transitions validated.
    ev = next(f for f in findings if f["rule"] == "eval_call")
    base = f"/api/v1/engineering/projects/{pid}/findings/{ev['id']}"
    assert client.patch(base, headers=_h(t),
                        json={"status": "verified"}).status_code == 409
    assert client.patch(base, headers=_h(t),
                        json={"status": "triaged"}).json()["status"] == "triaged"
    # Fix the file, rescan: finding is remediation-verified, row kept.
    client.post(f"/api/v1/engineering/projects/{pid}/files", headers=_h(t),
                json={"files": [{"path": "app.py",
                                 "content": "import requests\nx = 1\n"}]})
    r = client.post(f"/api/v1/sentinel/projects/{pid}/rescan", headers=_h(t),
                    json={"profile": "full"})
    assert ev["id"] in r.json()["sentinel_diff"]["verified_gone"]
    findings2 = client.get(f"/api/v1/engineering/projects/{pid}/findings",
                           headers=_h(t)).json()
    again = next(f for f in findings2 if f["id"] == ev["id"])
    assert again["status"] == "verified" and again["verified_at"]
    # Profile-scoped rescan does not verify kinds it did not scan.
    r = client.post(f"/api/v1/sentinel/projects/{pid}/rescan", headers=_h(t),
                    json={"profile": "secrets"})
    assert r.json()["sentinel_diff"]["verified_gone"] == []
    # Dashboard + threat model.
    dash = client.get("/api/v1/sentinel/dashboard", headers=_h(t)).json()
    assert dash["by_kind"]["container"] >= 3
    assert dash["vulnerability_status"] == "unknown"
    tm = client.get(f"/api/v1/sentinel/projects/{pid}/threat-model",
                    headers=_h(t)).json()
    assert tm["components"] and \
        tm["components"][0]["stride_checklist"][0]["status"] == "to_review"


def test_sentinel_triage_survives_line_move(client, two_users, sandbox):
    """Phase 6 audit regression: line-based fingerprint lost triage."""
    t = two_users["user1_token"]
    pid = _project(client, t, [{"path": "a.py",
                                "content": "x = eval('1')\n"}])
    client.post(f"/api/v1/engineering/projects/{pid}/scan", headers=_h(t))
    f = client.get(f"/api/v1/engineering/projects/{pid}/findings",
                   headers=_h(t)).json()[0]
    client.patch(f"/api/v1/engineering/projects/{pid}/findings/{f['id']}",
                 headers=_h(t), json={"status": "wontfix"})
    client.post(f"/api/v1/engineering/projects/{pid}/files", headers=_h(t),
                json={"files": [{"path": "a.py",
                                 "content": "# pad\n# pad\nx = eval('1')\n"}]})
    client.post(f"/api/v1/engineering/projects/{pid}/scan", headers=_h(t))
    rows = client.get(f"/api/v1/engineering/projects/{pid}/findings",
                      headers=_h(t)).json()
    row = next(r for r in rows if r["rule"] == "eval_call")
    assert row["id"] == f["id"] and row["status"] == "wontfix"
    assert row["line"] == 3


def test_simulation_isolation(client, two_users, sandbox):
    t = two_users["user1_token"]
    pid = _project(client, t, FILES7)
    client.post(f"/api/v1/engineering/projects/{pid}/scan", headers=_h(t))
    r = client.post(f"/api/v1/simulation/projects/{pid}/run", headers=_h(t),
                    json={"kind": "dependency_change",
                          "dependency": "requests",
                          "new_spec": "==2.34.2"})
    assert r.status_code == 201, r.text
    res = r.json()["result"]
    assert res["label"] == "simulation"
    assert res["original_unchanged"] is True
    assert res["manifest_diff"][0]["dependency"] == "requests"
    assert "app.py" in res["dependency_importers"]
    sim_deps = {d["name"]: d for d in
                res["simulated_profile_summary"]["dependencies"]}
    assert sim_deps["requests"]["pinned"] is True
    # Original manifest untouched: rescan still shows requests unpinned.
    prof = client.post(f"/api/v1/engineering/projects/{pid}/scan",
                       headers=_h(t)).json()["profile"]
    deps = {d["name"]: d for d in prof["dependencies"]}
    assert deps["requests"]["pinned"] is False
    # Config experiment with a path escape is refused.
    r = client.post(f"/api/v1/simulation/projects/{pid}/run", headers=_h(t),
                    json={"kind": "config_experiment", "file": "../evil.py",
                          "content": "x=1"})
    assert r.status_code in (403, 422)
    assert not list(sandbox.rglob("evil.py"))


def test_voice_parser_and_approval_refusal(client, two_users):
    t = two_users["user1_token"]
    r = client.post("/api/v1/voice/command", headers=_h(t),
                    json={"transcript": "approve the document creation"})
    d = r.json()
    assert d["intent"] == "approve" and d["executed"] is False
    assert d["requires_ui_confirmation"] is True
    assert d["wake_word_implemented"] is False
    assert client.get("/api/v1/tools/approvals", headers=_h(t)).json() == {
        "approvals": []}
    r = client.post("/api/v1/voice/command", headers=_h(t),
                    json={"transcript": "create task review the backend api"})
    assert r.json()["intent"] == "create_task" and r.json()["task_id"]
    r = client.post("/api/v1/voice/command", headers=_h(t),
                    json={"transcript": "status"})
    assert r.json()["intent"] == "status"
    assert r.json()["tasks_total"] >= 1
    r = client.post("/api/v1/voice/command", headers=_h(t),
                    json={"transcript": "sing me a song"})
    assert r.json()["intent"] == "unknown" and r.json()["executed"] is False
    st = client.get("/api/v1/voice/status", headers=_h(t)).json()
    assert st["wake_word"]["implemented"] is False
    assert st["command_parser"]["approval_by_voice"] is False


def test_proactive_evaluate_and_dedupe(client, two_users, sandbox):
    t = two_users["user1_token"]
    pid = _project(client, t, FILES7)
    client.post(f"/api/v1/engineering/projects/{pid}/scan", headers=_h(t))
    # Threshold 0 days: rescan-due + unpinned dependency both fire.
    client.patch("/api/v1/proactive/checks/project_rescan_due", headers=_h(t),
                 json={"threshold_days": 0})
    r = client.post("/api/v1/proactive/evaluate", headers=_h(t))
    assert r.status_code == 200, r.text
    assert r.json()["created_count"] >= 2
    assert r.json()["scheduling"] == "on_demand_only"
    r2 = client.post("/api/v1/proactive/evaluate", headers=_h(t))
    assert r2.json()["created_count"] == 0
    assert r2.json()["deduped_count"] >= 2
    notes = client.get("/api/v1/notifications", headers=_h(t)).json()
    assert notes["unread_count"] >= 2
    checks = client.get("/api/v1/proactive/checks", headers=_h(t)).json()
    assert {c["kind"] for c in checks["checks"]} == {
        "project_rescan_due", "dependency_stale", "task_stale"}
