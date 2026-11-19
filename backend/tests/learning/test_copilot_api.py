from app.core import gemini
from app.services.learning import copilot_service


def test_opted_out_gets_403_code(client, ready):
    r = client.post("/copilot/chat", headers=ready, json={"message": "hello"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "gemini_opted_out"


def test_chat_sends_pseudonymous_context_and_stores_history(client, ready, monkeypatch):
    client.post("/consent", headers=ready, json={"gemini_allowed": True})
    seen = {}

    def fake(system, contents):
        seen["system"], seen["contents"] = system, contents
        return "Do SQL today."

    monkeypatch.setattr(gemini, "generate_text", fake)
    r = client.post("/copilot/chat", headers=ready, json={"message": "What next? I am Ana Rao, ana@example.com"})
    assert r.status_code == 200 and r.json() == {"reply": "Do SQL today."}
    assert "ana" not in seen["system"].lower().replace("analysis", "") and "ana@example.com" not in seen["contents"][-1]["text"]
    assert "[removed]" in seen["contents"][-1]["text"]
    hist = client.get("/copilot/history", headers=ready).json()
    assert [m["role"] for m in hist] == ["user", "assistant"]


def test_unavailable_is_503_and_nothing_stored(client, ready, monkeypatch):
    client.post("/consent", headers=ready, json={"gemini_allowed": True})

    def boom(*a, **k):
        raise gemini.GeminiUnavailable("Gemini is not configured")

    monkeypatch.setattr(gemini, "generate_text", boom)
    assert client.post("/copilot/chat", headers=ready, json={"message": "hi"}).status_code == 503
    assert client.get("/copilot/history", headers=ready).json() == []


def test_rate_limit(client, ready, monkeypatch):
    client.post("/consent", headers=ready, json={"gemini_allowed": True})
    monkeypatch.setattr(gemini, "generate_text", lambda s, c: "ok")
    copilot_service.chat_limiter.clear()
    codes = [client.post("/copilot/chat", headers=ready, json={"message": "hi"}).status_code for _ in range(22)]
    assert codes[:20] == [200] * 20 and codes[20] == 429
    copilot_service.chat_limiter.clear()


def test_message_length_limit(client, ready):
    assert client.post("/copilot/chat", headers=ready, json={"message": "x" * 1001}).status_code == 422


def test_recovery_template_when_nothing_missed(client, ready):
    r = client.get("/copilot/recovery", headers=ready).json()
    assert r["source"] == "template" and "no missed tasks" in r["message"]


def test_gemini_module_is_unavailable_without_config(monkeypatch):
    import pytest

    from app.core.config import settings

    monkeypatch.setattr(settings, "gemini_model", "")
    with pytest.raises(gemini.GeminiUnavailable):
        gemini.generate_text("s", [{"role": "user", "text": "x"}])
