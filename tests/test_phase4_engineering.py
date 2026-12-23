"""Phase 4 engineering workspace tests: real sandbox fixtures via the
upload API, ownership isolation, X-Ray correctness, Sentinel redaction,
Digital Twin / impact, Project DNA CRUD."""
import pytest

SECRET = "sk-" + "A" * 32

FILES = [
    {"path": "pkg/__init__.py", "content": ""},
    {"path": "pkg/util.py", "content":
     "# TODO: refactor helper\n"
     "def helper(x):\n    return eval(x)\n"},
    {"path": "pkg/service.py", "content":
     "from pkg.util import helper\n"
     "from fastapi import APIRouter\n"
     "router = APIRouter()\n"
     "@router.get('/items')\n"
     "def items():\n    return helper('1')\n"
     "@router.post('/items')\n"
     "def create():\n    return {}\n"},
    {"path": "pkg/cycle_a.py", "content": "import pkg.cycle_b\n"},
    {"path": "pkg/cycle_b.py", "content": "import pkg.cycle_a\n"},
    {"path": "tests/test_util.py", "content":
     "from pkg.util import helper\n"
     "def test_helper():\n    assert helper('1+1') == 2\n"},
    {"path": "requirements.txt", "content":
     "fastapi==0.168.4\nrequests\nhttpx>=0.29\n"},
    {"path": "package.json", "content":
     '{"dependencies": {"react": "^19.0.0", "lodash": "4.17.21"}}'},
    {"path": "server.js", "content":
     "const express = require('express');\n"
     "const app = express();\n"
     "app.get('/health', (req, res) => res.json({ok: true}));\n"},
    {"path": "config.py", "content": f'API_KEY = "{SECRET}"\n'},
]


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    from core.config import settings
    monkeypatch.setattr(settings, "authorized_root", str(tmp_path))
    return tmp_path


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _project(client, token, files=FILES):
    r = client.post("/api/v1/engineering/projects", headers=_h(token),
                    json={"name": "Demo", "description": "fixture",
                          "repo_url": "https://github.com/example/demo"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    if files:
        r = client.post(f"/api/v1/engineering/projects/{pid}/files",
                        headers=_h(token), json={"files": files})
        assert r.status_code == 200, r.text
    return pid


def _scan(client, token, pid):
    r = client.post(f"/api/v1/engineering/projects/{pid}/scan",
                    headers=_h(token))
    assert r.status_code == 200, r.text
    return r


def test_project_crud_and_repo_url_validation(client, two_users, sandbox):
    t = two_users["user1_token"]
    bad = client.post("/api/v1/engineering/projects", headers=_h(t),
                      json={"name": "X", "repo_url": "file:///etc/passwd"})
    assert bad.status_code == 422
    pid = _project(client, t, files=None)
    rows = client.get("/api/v1/engineering/projects", headers=_h(t)).json()
    assert [p["id"] for p in rows] == [pid]
    assert rows[0]["scanned"] is False
    prof = client.get(f"/api/v1/engineering/projects/{pid}/profile",
                      headers=_h(t)).json()
    assert prof == {"scanned": False, "profile": None, "last_scanned_at": None}
    assert client.get(f"/api/v1/engineering/projects/{pid}/twin",
                      headers=_h(t)).status_code == 409
    assert client.post(f"/api/v1/engineering/projects/{pid}/impact",
                       headers=_h(t),
                       json={"changed_files": ["a.py"]}).status_code == 409
    assert client.delete(f"/api/v1/engineering/projects/{pid}",
                         headers=_h(t)).status_code == 204
    assert client.get(f"/api/v1/engineering/projects/{pid}",
                      headers=_h(t)).status_code == 404


def test_ownership_isolation(client, two_users, sandbox):
    pid = _project(client, two_users["user1_token"])
    other = _h(two_users["user2_token"])
    base = f"/api/v1/engineering/projects/{pid}"
    assert client.get(base, headers=other).status_code == 404
    assert client.post(base + "/scan", headers=other).status_code == 404
    assert client.get(base + "/profile", headers=other).status_code == 404
    assert client.get(base + "/findings", headers=other).status_code == 404
    assert client.get(base + "/notes", headers=other).status_code == 404
    assert client.post(base + "/notes", headers=other,
                       json={"title": "x"}).status_code == 404
    assert client.delete(base, headers=other).status_code == 404
    assert client.get("/api/v1/engineering/projects",
                      headers=other).json() == []


def test_upload_path_confinement(client, two_users, sandbox):
    t = two_users["user1_token"]
    pid = _project(client, t, files=None)
    for path in ("../escape.py", "/etc/passwd", "a/../../escape.py"):
        r = client.post(f"/api/v1/engineering/projects/{pid}/files",
                        headers=_h(t),
                        json={"files": [{"path": path, "content": "x"}]})
        assert r.status_code in (403, 422), (path, r.text)
    assert not list(sandbox.rglob("escape.py"))


def test_scan_xray_correctness_and_incremental(client, two_users, sandbox):
    t = two_users["user1_token"]
    pid = _project(client, t)
    prof = _scan(client, t, pid).json()["profile"]
    assert prof["file_count"] == len(FILES)
    assert prof["languages"]["Python"] > 0
    assert prof["languages"]["JavaScript"] > 0
    endpoints = {(e["method"], e["path"])
                 for e in prof["api_intelligence"]["endpoints"]}
    assert ("GET", "/items") in endpoints
    assert ("POST", "/items") in endpoints
    assert ("GET", "/health") in endpoints
    deps = {d["name"]: d for d in prof["dependencies"]}
    assert deps["fastapi"]["pinned"] is True
    assert deps["requests"]["pinned"] is False
    assert deps["react"]["pinned"] is False
    assert deps["lodash"]["pinned"] is True
    assert prof["dependency_intelligence"]["vulnerability_status"] == "unknown"
    assert prof["import_graph"]["pkg/service.py"] == ["pkg/util.py"]
    assert any(set(c) == {"pkg/cycle_a.py", "pkg/cycle_b.py"}
               for c in prof["circular_dependencies"])
    assert prof["tech_debt"]["todo_fixme_count"] == 1
    assert {c["name"] for c in prof["components"]} >= {"pkg", "tests", "(root)"}
    assert prof["incremental"]["has_previous"] is False
    # Modify one file, rescan: hash-based incremental detection.
    client.post(f"/api/v1/engineering/projects/{pid}/files", headers=_h(t),
                json={"files": [{"path": "pkg/util.py",
                                 "content": "def helper(x):\n    return x\n"}]})
    prof2 = _scan(client, t, pid).json()["profile"]
    inc = prof2["incremental"]
    assert inc["has_previous"] is True
    assert inc["changed"] == ["pkg/util.py"]
    assert inc["added"] == [] and inc["removed"] == []
    assert inc["unchanged_count"] == len(FILES) - 1


def test_sentinel_secret_redaction_and_triage(client, two_users, sandbox):
    t = two_users["user1_token"]
    pid = _project(client, t)
    r = _scan(client, t, pid)
    assert SECRET not in r.text  # never in profile/response
    findings = client.get(f"/api/v1/engineering/projects/{pid}/findings",
                          headers=_h(t)).json()
    assert SECRET not in str(findings)
    rules = {(f["rule"], f["file"]) for f in findings}
    assert ("provider_api_key", "config.py") in rules
    assert ("eval_call", "pkg/util.py") in rules
    secret_f = next(f for f in findings if f["kind"] == "secret")
    assert secret_f["severity"] == "critical"
    assert secret_f["confidence"] == "likely"
    assert secret_f["status"] == "open"
    # Triage persists across a rescan (fingerprint match).
    r = client.patch(
        f"/api/v1/engineering/projects/{pid}/findings/{secret_f['id']}",
        headers=_h(t), json={"status": "acknowledged"})
    assert r.status_code == 200 and r.json()["status"] == "acknowledged"
    _scan(client, t, pid)
    findings2 = client.get(f"/api/v1/engineering/projects/{pid}/findings",
                           headers=_h(t)).json()
    again = next(f for f in findings2 if f["rule"] == "provider_api_key")
    assert again["status"] == "acknowledged"


def test_twin_and_impact_regression(client, two_users, sandbox):
    t = two_users["user1_token"]
    pid = _project(client, t)
    _scan(client, t, pid)
    twin = client.get(f"/api/v1/engineering/projects/{pid}/twin",
                      headers=_h(t)).json()
    node_ids = {n["id"] for n in twin["nodes"]}
    assert "component:pkg" in node_ids
    assert "file:pkg/util.py" in node_ids
    assert any(e["type"] == "imports" and e["from"] == "file:pkg/service.py"
               and e["to"] == "file:pkg/util.py" for e in twin["edges"])
    impact = client.post(f"/api/v1/engineering/projects/{pid}/impact",
                         headers=_h(t),
                         json={"changed_files": ["pkg/util.py", "nope.py"]}).json()
    assert "pkg/service.py" in impact["directly_affected"]
    assert "tests/test_util.py" in impact["likely_tests"]
    assert impact["unknown_files"] == ["nope.py"]
    assert "pkg" in impact["affected_components"]
    assert any(e["path"] == "/items" for e in impact["affected_endpoints"])


def test_project_dna_notes_crud(client, two_users, sandbox):
    t, other = two_users["user1_token"], two_users["user2_token"]
    pid = _project(client, t, files=None)
    r = client.post(f"/api/v1/engineering/projects/{pid}/notes",
                    headers=_h(t),
                    json={"kind": "decision", "title": "Use FastAPI",
                          "body": "Chosen for async support"})
    assert r.status_code == 201, r.text
    nid = r.json()["id"]
    bad = client.post(f"/api/v1/engineering/projects/{pid}/notes",
                      headers=_h(t), json={"kind": "bogus", "title": "x"})
    assert bad.status_code == 422
    notes = client.get(f"/api/v1/engineering/projects/{pid}/notes",
                       headers=_h(t)).json()
    assert [n["title"] for n in notes] == ["Use FastAPI"]
    r = client.patch(f"/api/v1/engineering/projects/{pid}/notes/{nid}",
                     headers=_h(t), json={"kind": "convention"})
    assert r.json()["kind"] == "convention"
    assert client.patch(f"/api/v1/engineering/projects/{pid}/notes/{nid}",
                        headers=_h(other),
                        json={"title": "hijack"}).status_code == 404
    assert client.delete(f"/api/v1/engineering/projects/{pid}/notes/{nid}",
                         headers=_h(t)).status_code == 204
    assert client.get(f"/api/v1/engineering/projects/{pid}/notes",
                      headers=_h(t)).json() == []


def test_emergency_stop_blocks_scan_and_upload(client, two_users, sandbox):
    t = two_users["user1_token"]
    pid = _project(client, t)
    client.post("/api/v1/tools/emergency-stop", headers=_h(t))
    try:
        assert client.post(f"/api/v1/engineering/projects/{pid}/scan",
                           headers=_h(t)).status_code == 423
        assert client.post(f"/api/v1/engineering/projects/{pid}/files",
                           headers=_h(t), json={"files": [
                               {"path": "a.py", "content": "x=1"}]}
                           ).status_code == 423
    finally:
        client.post("/api/v1/tools/emergency-stop/resume", headers=_h(t))
    assert client.post(f"/api/v1/engineering/projects/{pid}/scan",
                       headers=_h(t)).status_code == 200


def test_scan_unit_placeholder_and_risky_patterns(tmp_path):
    from core.engineering import scan_project
    (tmp_path / "a.py").write_text(
        'password = "changeme-please"\n'
        "import subprocess, yaml\n"
        "subprocess.run(cmd, shell=True)\n"
        "data = yaml.load(text)\n")
    (tmp_path / "big.py").write_text("x = 1\n" * 600)
    out = scan_project(tmp_path)
    rules = {f["rule"] for f in out["findings"]}
    assert "hardcoded_credential" not in rules  # placeholder excluded
    assert {"shell_true", "yaml_unsafe_load"} <= rules
    assert out["profile"]["tech_debt"]["large_files"] == [
        {"file": "big.py", "lines": 601}]


def test_upload_rejected_atomically_no_partial_write(client, two_users,
                                                     sandbox):
    """Phase 5 audit regression: a bad path late in an upload list must
    not leave earlier files written, and '.' must not resolve to the
    sandbox directory itself."""
    t = two_users["user1_token"]
    pid = _project(client, t, files=None)
    r = client.post(f"/api/v1/engineering/projects/{pid}/files",
                    headers=_h(t), json={"files": [
                        {"path": "good.py", "content": "x = 1\n"},
                        {"path": "../escape.py", "content": "x = 2\n"}]})
    assert r.status_code in (403, 422)
    assert not list(sandbox.rglob("good.py"))  # nothing was written
    r = client.post(f"/api/v1/engineering/projects/{pid}/files",
                    headers=_h(t), json={"files": [
                        {"path": ".", "content": "x = 1\n"}]})
    assert r.status_code in (403, 422)


def test_twin_dependency_nodes_deduplicated():
    """Phase 5 audit regression: same dependency in two manifests must
    produce one twin node, not duplicate ids."""
    from core.engineering import digital_twin
    profile = {"components": [], "inventory": [], "import_graph": {},
               "dependencies": [
                   {"name": "fastapi", "ecosystem": "pypi",
                    "spec": "==1", "pinned": True},
                   {"name": "fastapi", "ecosystem": "pypi",
                    "spec": "==1", "pinned": True}],
               "circular_dependencies": [], "scanned_at": None}
    twin = digital_twin(profile)
    ids = [n["id"] for n in twin["nodes"]]
    assert ids.count("dependency:pypi:fastapi") == 1
    assert len(ids) == len(set(ids))
