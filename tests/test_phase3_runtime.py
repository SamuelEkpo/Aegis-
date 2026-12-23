"""Phase 3 agent runtime + Phase 2 audit-fix tests."""
import json

import httpx
import pytest

from providers.gateway import (ModelGateway, NvidiaNimAdapter, ProviderError,
                               prepare_context)


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _task(client, token, steps, **kw):
    r = client.post("/api/v1/agent/tasks", headers=_auth(token),
                    json={"title": "t", "steps": steps, **kw})
    assert r.status_code == 200, r.text
    return r.json()


# --- Phase 2 audit fixes -------------------------------------------------

def test_audit_invalid_role_rejected():
    with pytest.raises(ProviderError):
        prepare_context([{"role": "tool", "content": "x"}])


def test_audit_context_budget_hard_cap():
    msgs = [{"role": "system", "content": "s" * 500},
            {"role": "user", "content": "u" * 500}]
    out = prepare_context(msgs, max_chars=200)
    assert sum(len(m["content"]) for m in out) <= 200


def test_audit_malformed_tool_args_not_silently_emptied():
    def handler(request):
        return httpx.Response(200, json={"model": "m", "choices": [{
            "message": {"content": "", "tool_calls": [
                {"id": "1", "function": {"name": "x", "arguments": "{bad"}}]},
            "finish_reason": "tool_calls"}]})
    a = NvidiaNimAdapter(api_key="k", transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError):
        a.complete([{"role": "user", "content": "hi"}])


def test_audit_nvidia_stream_tool_calls_accumulated():
    lines = [
        'data: {"model":"m","choices":[{"delta":{"tool_calls":[{"index":0,"id":"c1","function":{"name":"get_system_status","arguments":"{\\"a\\":"}}]},"finish_reason":null}]}',
        'data: {"model":"m","choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"1}"}}]},"finish_reason":"tool_calls"}]}',
        "data: [DONE]",
    ]
    def handler(request):
        return httpx.Response(200, text="\n".join(lines),
                              headers={"content-type": "text/event-stream"})
    a = NvidiaNimAdapter(api_key="k", transport=httpx.MockTransport(handler))
    chunks = list(a.stream([{"role": "user", "content": "hi"}]))
    calls = [c for ch in chunks for c in ch.tool_calls]
    assert len(calls) == 1 and calls[0].name == "get_system_status"
    assert calls[0].arguments == {"a": 1}


def test_audit_circuit_breaker_skips_default_too():
    calls = {"n": 0}
    def handler(request):
        calls["n"] += 1
        return httpx.Response(500, json={})
    gw = ModelGateway(adapters=[NvidiaNimAdapter(
        api_key="k", transport=httpx.MockTransport(handler))])
    for _ in range(3):
        with pytest.raises(ProviderError):
            gw.complete([{"role": "user", "content": "hi"}])
    before = calls["n"]
    with pytest.raises(ProviderError):
        gw.complete([{"role": "user", "content": "hi"}])
    assert calls["n"] == before  # open circuit: no probe until cooldown


# --- Phase 3 runtime -----------------------------------------------------

def test_runtime_dependency_graph_and_verifier(client, regular_user_token):
    t = _task(client, regular_user_token, [
        {"tool_name": "get_system_status"},
        {"tool_name": "list_authorized_files", "depends_on": [1]}],
        acceptance_criteria=[{"type": "all_steps_completed"},
                             {"type": "output_contains", "step": 1,
                              "text": "operational"}])
    r = client.post(f"/api/v1/agent/tasks/{t['id']}/run",
                    headers=_auth(regular_user_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "completed" and body["result"]["verified"] is True
    assert body["checkpoint"]["completed_step_numbers"] == [1, 2]
    # Idempotent re-run: terminal task returned unchanged.
    r2 = client.post(f"/api/v1/agent/tasks/{t['id']}/run",
                     headers=_auth(regular_user_token))
    assert r2.json()["status"] == "completed"


def test_runtime_verifier_failure_fails_task(client, regular_user_token):
    t = _task(client, regular_user_token, [{"tool_name": "get_system_status"}],
              acceptance_criteria=[{"type": "output_contains", "step": 1,
                                    "text": "NOT-THERE"}])
    r = client.post(f"/api/v1/agent/tasks/{t['id']}/run",
                    headers=_auth(regular_user_token))
    assert r.json()["status"] == "failed"
    assert r.json()["result"]["verified"] is False


def test_runtime_approval_pause_resume_no_reexecute(client, regular_user_token):
    t = _task(client, regular_user_token, [
        {"tool_name": "create_text_document",
         "arguments": {"filename": "phase3.txt", "content": "hello"}}])
    r = client.post(f"/api/v1/agent/tasks/{t['id']}/run",
                    headers=_auth(regular_user_token))
    assert r.json()["status"] == "awaiting_approval"
    approvals = client.get("/api/v1/tools/approvals",
                           headers=_auth(regular_user_token)).json()["approvals"]
    assert len(approvals) == 1
    ok = client.post(f"/api/v1/tools/approvals/{approvals[0]['approval_id']}/approve",
                     headers=_auth(regular_user_token))
    assert ok.status_code == 200, ok.text
    # Resume adopts captured output; file exists once, no 409 re-execute.
    r2 = client.post(f"/api/v1/agent/tasks/{t['id']}/run",
                     headers=_auth(regular_user_token))
    assert r2.json()["status"] == "completed", r2.text


def test_runtime_bounded_retry_then_fail(client, regular_user_token):
    t = _task(client, regular_user_token, [
        {"tool_name": "search_authorized_files", "arguments": {},
         "max_attempts": 2}])  # missing query -> 422 each attempt
    r = client.post(f"/api/v1/agent/tasks/{t['id']}/run",
                    headers=_auth(regular_user_token))
    assert r.json()["status"] == "failed"
    detail = client.get(f"/api/v1/agent/tasks/{t['id']}",
                        headers=_auth(regular_user_token)).json()
    assert detail["steps"][0]["status"] == "failed"


def test_runtime_plan_validation_and_ownership(client, two_users):
    bad = client.post("/api/v1/agent/tasks", headers=_auth(two_users["user1_token"]),
                      json={"title": "x", "steps": [{"tool_name": "shell"}]})
    assert bad.status_code == 422
    bad2 = client.post("/api/v1/agent/tasks", headers=_auth(two_users["user1_token"]),
                       json={"title": "x", "steps": [
                           {"tool_name": "get_system_status", "depends_on": [2]}]})
    assert bad2.status_code == 422
    t = _task(client, two_users["user1_token"], [{"tool_name": "get_system_status"}])
    other = client.get(f"/api/v1/agent/tasks/{t['id']}",
                       headers=_auth(two_users["user2_token"]))
    assert other.status_code == 404


def test_runtime_pause_resume_cancel(client, regular_user_token):
    t = _task(client, regular_user_token, [{"tool_name": "get_system_status"}])
    p = client.post(f"/api/v1/agent/tasks/{t['id']}/pause",
                    headers=_auth(regular_user_token))
    assert p.json()["status"] == "paused"
    blocked = client.post(f"/api/v1/agent/tasks/{t['id']}/run",
                          headers=_auth(regular_user_token))
    assert blocked.status_code == 409
    r = client.post(f"/api/v1/agent/tasks/{t['id']}/resume",
                    headers=_auth(regular_user_token))
    assert r.json()["status"] == "completed"
