"""Phase 5 memory tests: isolation, BM25 ranking, supersede/history,
deletion+tombstone, graph ingest/neighbors/path, outcome ledger stats,
delta sync + optimistic-concurrency conflict, secret rejection, context
bundle budget, export/delete-all, expiry."""
import hashlib

import pytest

SECRET = "sk-" + "a" * 32


def _h(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    from core.config import settings
    monkeypatch.setattr(settings, "authorized_root", str(tmp_path))
    return tmp_path


def _mem(client, token, content, **kw):
    r = client.post("/api/v1/memory/memories", headers=_h(token),
                    json={"content": content, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _project_scanned(client, token):
    r = client.post("/api/v1/engineering/projects", headers=_h(token),
                    json={"name": "Demo"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    files = [
        {"path": "pkg/util.py", "content": "def helper(x):\n    return x\n"},
        {"path": "pkg/service.py", "content":
         "from pkg.util import helper\nfrom fastapi import APIRouter\n"
         "router = APIRouter()\n@router.get('/items')\n"
         "def items():\n    return helper(1)\n"},
        {"path": "requirements.txt", "content": "fastapi==0.168.4\n"},
    ]
    r = client.post(f"/api/v1/engineering/projects/{pid}/files",
                    headers=_h(token), json={"files": files})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/engineering/projects/{pid}/scan",
                    headers=_h(token))
    assert r.status_code == 200, r.text
    return pid


def test_memory_crud_isolation_and_provenance(client, two_users):
    t, other = two_users["user1_token"], two_users["user2_token"]
    m = _mem(client, t, "Samuel prefers concise status reports",
             kind="preference", tags=["Comms", "comms"],
             source="conversation:42", created_by="agent", confidence=0.9)
    assert m["kind"] == "preference" and m["tags"] == ["comms"]
    assert m["provenance"] == {"source": "conversation:42",
                               "created_by": "agent"}
    assert m["version"] == 1 and m["status"] == "active"
    base = f"/api/v1/memory/memories/{m['id']}"
    assert client.get(base, headers=_h(other)).status_code == 404
    assert client.patch(base, headers=_h(other),
                        json={"expected_version": 1,
                              "content": "hijack"}).status_code == 404
    assert client.post(base + "/correct", headers=_h(other),
                       json={"content": "hijack"}).status_code == 404
    assert client.delete(base, headers=_h(other)).status_code == 404
    assert client.get("/api/v1/memory/memories",
                      headers=_h(other)).json() == []
    assert client.get("/api/v1/memory/memories/search?q=concise",
                      headers=_h(other)).json()["results"] == []
    bad = client.post("/api/v1/memory/memories", headers=_h(t),
                      json={"kind": "bogus", "content": "x"})
    assert bad.status_code == 422
    # Unknown / other-user project reference is 404, never attached.
    r = client.post("/api/v1/memory/memories", headers=_h(other),
                    json={"content": "x", "kind": "project",
                          "project_id": m["id"]})
    assert r.status_code == 404


def test_bm25_ranking_filters_and_explanation(client, two_users):
    t = two_users["user1_token"]
    _mem(client, t, "The deployment uses Railway for the backend API",
         kind="project", tags=["deploy"])
    _mem(client, t, "Railway Railway Railway deployment deployment notes "
                    "for the backend", kind="project", tags=["deploy"],
         title="Railway deployment")
    _mem(client, t, "Cooking rice needs water and patience",
         kind="conversation")
    out = client.get("/api/v1/memory/memories/search",
                     headers=_h(t),
                     params={"q": "railway deployment backend"}).json()
    assert "no embeddings" in out["method"]
    results = out["results"]
    assert len(results) == 2  # rice memory does not match
    assert results[0]["title"] == "Railway deployment"
    assert results[0]["score"] > results[1]["score"] > 0
    comp = results[0]["score_components"]
    assert comp["bm25"] > 0 and "railway" in comp["matched_terms"]
    assert "lexical BM25" in comp["method"]
    # kind + tag filters
    out = client.get("/api/v1/memory/memories/search", headers=_h(t),
                     params={"q": "railway", "kind": "conversation"}).json()
    assert out["results"] == []
    out = client.get("/api/v1/memory/memories/search", headers=_h(t),
                     params={"q": "railway", "tag": "deploy"}).json()
    assert len(out["results"]) == 2
    # Empty query: recent first, honestly labelled score 0.
    out = client.get("/api/v1/memory/memories/search", headers=_h(t)).json()
    assert out["results"][0]["score"] == 0.0


def test_supersede_correction_history(client, two_users):
    t = two_users["user1_token"]
    m = _mem(client, t, "Backend runs on Render free tier", kind="project")
    r = client.post(f"/api/v1/memory/memories/{m['id']}/correct",
                    headers=_h(t),
                    json={"content": "Backend runs on Railway trial",
                          "expected_version": 1})
    assert r.status_code == 201, r.text
    new = r.json()
    assert new["version"] == 2 and new["supersedes_id"] == m["id"]
    old = client.get(f"/api/v1/memory/memories/{m['id']}",
                     headers=_h(t)).json()
    assert old["status"] == "superseded"
    assert old["superseded_by_id"] == new["id"]
    assert old["invalidated_at"] is not None
    # Search sees only the corrected version; history retains both.
    out = client.get("/api/v1/memory/memories/search", headers=_h(t),
                     params={"q": "backend runs"}).json()
    assert [x["id"] for x in out["results"]] == [new["id"]]
    hist = client.get(f"/api/v1/memory/memories/{new['id']}/history",
                      headers=_h(t)).json()["history"]
    assert [x["version"] for x in hist] == [1, 2]
    # Correcting / patching the superseded row is a conflict.
    assert client.post(f"/api/v1/memory/memories/{m['id']}/correct",
                       headers=_h(t),
                       json={"content": "again"}).status_code == 409
    assert client.patch(f"/api/v1/memory/memories/{m['id']}", headers=_h(t),
                        json={"expected_version": 1,
                              "content": "again"}).status_code == 409


def test_secret_rejection_and_context_redaction(client, two_users):
    t = two_users["user1_token"]
    for content in (f"the key is {SECRET}",
                    'api_key = "supersecretvalue123"',
                    "aws AKIA" + "A" * 16):
        r = client.post("/api/v1/memory/memories", headers=_h(t),
                        json={"content": content})
        assert r.status_code == 422, content
        assert SECRET not in r.text
    assert client.get("/api/v1/memory/memories", headers=_h(t)).json() == []
    _mem(client, t, "deployment checklist for railway backend")
    bundle = client.post("/api/v1/memory/context", headers=_h(t),
                         json={"query": "railway deployment",
                               "char_budget": 500}).json()
    assert bundle["chars_used"] <= 500
    assert bundle["memories"] and bundle["memories"][0]["provenance"]


def test_deletion_tombstone_export_delete_all(client, two_users):
    t, other = two_users["user1_token"], two_users["user2_token"]
    a = _mem(client, t, "alpha memory to delete")
    b = _mem(client, t, "beta memory to keep")
    _mem(client, other, "other user memory")
    export = client.get("/api/v1/memory/memories/export",
                        headers=_h(t)).json()
    assert export["count"] == 2
    assert {m["id"] for m in export["memories"]} == {a["id"], b["id"]}
    assert client.delete(f"/api/v1/memory/memories/{a['id']}",
                         headers=_h(t)).status_code == 204
    assert client.get(f"/api/v1/memory/memories/{a['id']}",
                      headers=_h(t)).status_code == 404
    sync = client.get("/api/v1/memory/memories/sync", headers=_h(t)).json()
    tombs = [e for e in sync["events"] if e["type"] == "tombstone"]
    assert [x["memory_id"] for x in tombs] == [a["id"]]
    assert "alpha" not in str(tombs)  # tombstone carries no content
    # Delete-all requires explicit confirmation and is owner-scoped.
    assert client.delete("/api/v1/memory/memories",
                         headers=_h(t)).status_code == 422
    r = client.delete("/api/v1/memory/memories?confirm=true", headers=_h(t))
    assert r.json() == {"deleted": 1}
    assert client.get("/api/v1/memory/memories", headers=_h(t)).json() == []
    assert len(client.get("/api/v1/memory/memories",
                          headers=_h(other)).json()) == 1


def test_delta_sync_cursor_and_version_conflict(client, two_users):
    t = two_users["user1_token"]
    a = _mem(client, t, "first synced memory")
    sync1 = client.get("/api/v1/memory/memories/sync", headers=_h(t)).json()
    assert [e["memory"]["id"] for e in sync1["events"]
            if e["type"] == "memory"] == [a["id"]]
    cursor = sync1["next_cursor"]
    assert cursor
    # No changes after cursor.
    sync2 = client.get("/api/v1/memory/memories/sync", headers=_h(t),
                       params={"cursor": cursor}).json()
    assert sync2["events"] == [] and sync2["has_more"] is False
    # Update with correct version, then a stale device write conflicts.
    r = client.patch(f"/api/v1/memory/memories/{a['id']}", headers=_h(t),
                     json={"expected_version": 1,
                           "content": "first synced memory, edited"})
    assert r.status_code == 200 and r.json()["version"] == 2
    stale = client.patch(f"/api/v1/memory/memories/{a['id']}", headers=_h(t),
                         json={"expected_version": 1,
                               "content": "stale device overwrite"})
    assert stale.status_code == 409
    got = client.get(f"/api/v1/memory/memories/{a['id']}",
                     headers=_h(t)).json()
    assert got["content"] == "first synced memory, edited"
    # Delta after cursor contains exactly the update.
    sync3 = client.get("/api/v1/memory/memories/sync", headers=_h(t),
                       params={"cursor": cursor}).json()
    assert len(sync3["events"]) == 1
    assert sync3["events"][0]["memory"]["version"] == 2
    bad = client.get("/api/v1/memory/memories/sync", headers=_h(t),
                     params={"cursor": "not-a-cursor"})
    assert bad.status_code == 422


def test_graph_ingest_neighbors_path_and_isolation(client, two_users,
                                                    sandbox):
    t, other = two_users["user1_token"], two_users["user2_token"]
    pid = _project_scanned(client, t)
    r = client.post(f"/api/v1/memory/graph/projects/{pid}/ingest",
                    headers=_h(other))
    assert r.status_code == 404
    r = client.post(f"/api/v1/memory/graph/projects/{pid}/ingest",
                    headers=_h(t))
    assert r.status_code == 200, r.text
    assert r.json()["entities"] >= 6 and r.json()["relations"] >= 5
    # Idempotent re-ingest: same counts, no duplicates.
    r2 = client.post(f"/api/v1/memory/graph/projects/{pid}/ingest",
                     headers=_h(t)).json()
    assert r2["entities"] == r.json()["entities"]
    entities = client.get("/api/v1/memory/graph/entities", headers=_h(t),
                          params={"project_id": pid}).json()
    by_name = {(e["entity_type"], e["name"]): e for e in entities}
    assert ("file", "pkg/util.py") in by_name
    assert ("endpoint", "GET /items") in by_name
    assert ("dependency", "pypi:fastapi") in by_name
    assert all(e["provenance"]["source"].startswith("project_scan:")
               for e in entities)
    assert client.get("/api/v1/memory/graph/entities",
                      headers=_h(other)).json() == []
    util = by_name[("file", "pkg/util.py")]
    service = by_name[("file", "pkg/service.py")]
    nb = client.get(f"/api/v1/memory/graph/entities/{util['id']}/neighbors",
                    headers=_h(t), params={"depth": 1}).json()
    names = {n["name"] for n in nb["nodes"]}
    assert "pkg/service.py" in names  # imports edge, undirected query
    assert any(e["relation_type"] == "imports" for e in nb["edges"])
    path = client.get("/api/v1/memory/graph/path", headers=_h(t),
                      params={"from_id": service["id"],
                              "to_id": by_name[("endpoint",
                                                 "GET /items")]["id"]}).json()
    assert path["found"] is True and path["hops"] == 1
    # Memory link into the graph + context bundle graph facts.
    m = _mem(client, t, "util helper is used by the items endpoint",
             kind="project", project_id=pid)
    link = client.post(f"/api/v1/memory/memories/{m['id']}/links",
                       headers=_h(t),
                       json={"target_entity_id": util["id"],
                             "relation_type": "about"})
    assert link.status_code == 201, link.text
    bundle = client.post("/api/v1/memory/context", headers=_h(t),
                         json={"query": "util items endpoint",
                               "project_id": pid,
                               "char_budget": 2000}).json()
    assert bundle["chars_used"] <= 2000
    assert bundle["memories"][0]["id"] == m["id"]
    assert any("imports" in f["fact"] for f in bundle["graph_facts"])
    assert all(f["provenance"]["source"] for f in bundle["graph_facts"])


def test_outcome_ledger_stats_and_verification(client, two_users):
    t, other = two_users["user1_token"], two_users["user2_token"]
    stats = client.get("/api/v1/memory/outcomes/stats", headers=_h(t)).json()
    assert stats["total_records"] == 0 and stats["success_rate"] is None
    # Unverified claims are refused.
    r = client.post("/api/v1/memory/outcomes", headers=_h(t),
                    json={"verdict": "success", "tool": "scan"})
    assert r.status_code == 422
    ev = hashlib.sha256(b"tests passed").hexdigest()
    for verdict, tool in (("success", "scan"), ("success", "scan"),
                          ("failure", "scan"), ("partial", "deploy")):
        r = client.post("/api/v1/memory/outcomes", headers=_h(t),
                        json={"verdict": verdict, "tool": tool,
                              "approach": "bm25",
                              "evidence": f"evidence-{verdict}-{tool}"})
        assert r.status_code == 201, r.text
        assert len(r.json()["evidence_hash"]) == 64
    r = client.post("/api/v1/memory/outcomes", headers=_h(t),
                    json={"verdict": "success", "tool": "scan",
                          "evidence_hash": ev})
    assert r.json()["evidence_hash"] == ev
    stats = client.get("/api/v1/memory/outcomes/stats", headers=_h(t)).json()
    assert stats["total_records"] == 5
    assert stats["by_tool"]["scan"] == {"total": 4, "success": 3,
                                        "failure": 1, "partial": 0,
                                        "success_rate": 0.75}
    assert stats["by_approach"]["bm25"]["total"] == 4
    # Isolation: other user sees an empty ledger.
    assert client.get("/api/v1/memory/outcomes",
                      headers=_h(other)).json() == []
    # Task-linked outcome must match the task's verified status.
    task = client.post("/api/v1/agent/tasks", headers=_h(t),
                       json={"title": "pending task"}).json()
    r = client.post("/api/v1/memory/outcomes", headers=_h(t),
                    json={"verdict": "success", "task_id": task["id"],
                          "evidence": "claimed"})
    assert r.status_code == 409  # task not completed/failed
    r = client.post(f"/api/v1/memory/outcomes/from-task/{task['id']}",
                    headers=_h(t))
    assert r.status_code == 409


def test_expiry_and_context_budget(client, two_users):
    t = two_users["user1_token"]
    _mem(client, t, "expired railway note", kind="project",
         expires_at="2020-01-01T00:00:00Z")
    _mem(client, t, "railway " * 200, kind="project")
    out = client.get("/api/v1/memory/memories/search", headers=_h(t),
                     params={"q": "railway"}).json()
    assert len(out["results"]) == 1  # expired excluded from retrieval
    listed = client.get("/api/v1/memory/memories", headers=_h(t),
                        params={"include_expired": True}).json()
    assert len(listed) == 2
    bundle = client.post("/api/v1/memory/context", headers=_h(t),
                         json={"query": "railway",
                               "char_budget": 300}).json()
    assert bundle["chars_used"] <= 300 and bundle["truncated"] is True
    assert bundle["approx_tokens"] == bundle["chars_used"] // 4
