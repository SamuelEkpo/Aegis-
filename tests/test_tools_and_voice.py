import os
def hdr(t): return {"Authorization":f"Bearer {t}"}
def test_tools_allowlist_and_approval(client,regular_user_token,tmp_path,monkeypatch):
    monkeypatch.setenv("AEGIS_AUTHORIZED_ROOT",str(tmp_path))
    h=hdr(regular_user_token)
    r=client.get("/api/v1/tools",headers=h); assert r.status_code==200 and len(r.json()["tools"])==8
    assert client.post("/api/v1/tools/execute",headers=h,json={"tool":"shell","arguments":{}}).status_code==403
    r=client.post("/api/v1/tools/execute",headers=h,json={"tool":"get_system_status"}); assert r.json()["status"]=="completed"
    r=client.post("/api/v1/tools/execute",headers=h,json={"tool":"create_text_document","arguments":{"filename":"a.md","content":"hi"}})
    assert r.json()["status"]=="approval_required" and not list(tmp_path.rglob("a.md"))
    r=client.post("/api/v1/tools/execute",headers=h,json={"tool":"create_text_document","approved":True,"arguments":{"filename":"a.md","content":"hi"}})
    assert r.json()["status"]=="completed" and [f.read_text() for f in tmp_path.rglob("a.md")]==["hi"]  # per-user sandbox subdir
    assert client.post("/api/v1/tools/execute",headers=h,json={"tool":"list_authorized_files","arguments":{"path":"../"}}).status_code==403
    r=client.post("/api/v1/tools/execute",headers=h,json={"tool":"search_authorized_files","arguments":{"query":"a.m"}}); assert r.json()["result"]["matches"]==["a.md"]
    r=client.post("/api/v1/tools/execute",headers=h,json={"tool":"create_reminder","arguments":{"title":"Call","when":"tomorrow"}}); assert r.json()["status"]=="completed"
    r=client.post("/api/v1/tools/execute",headers=h,json={"tool":"open_application","arguments":{"application":"camera"}}); assert r.json()["status"]=="approval_required"
    r=client.post("/api/v1/tools/execute",headers=h,json={"tool":"open_application","approved":True,"arguments":{"application":"camera"}}); assert r.json()["status"]=="queued_for_device"
    assert client.post("/api/v1/tools/execute",json={"tool":"get_system_status"}).status_code==401
def test_voice_honest_stub(client,regular_user_token):
    r=client.get("/api/v1/voice/status",headers=hdr(regular_user_token)); d=r.json()
    assert d["manual_activation"] and not d["wake_word"]["implemented"] and d["offline_stt"]["implemented"] and d["tts"]["implemented"]
def test_security_headers(client):
    r=client.get("/health"); assert r.headers["x-content-type-options"]=="nosniff"
