from core.config import settings
def test_rate_limit_429(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 3)
    codes=[client.get("/health").status_code for _ in range(6)]
    assert 429 in codes
    r=client.get("/health"); assert r.status_code==429 and r.headers.get("retry-after")
