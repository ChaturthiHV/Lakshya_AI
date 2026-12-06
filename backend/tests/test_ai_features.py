"""Tests for the rewritten AI features (no network: the model call is replaced by a fake)."""
import asyncio
import json

import pytest

from app.services import ai_service as ai


@pytest.fixture()
def fake_cache(monkeypatch):
    store = {}
    monkeypatch.setattr(ai, "_get_cached", lambda db, k: store.get(k))
    monkeypatch.setattr(ai, "_save_cache", lambda db, k, f, l, h, r, m: store.__setitem__(k, r))
    return store


def _llm(monkeypatch, payload):
    async def fake(prompt, json_mode=False, temperature=0.25, max_output_tokens=4096):
        return (payload if isinstance(payload, str) else json.dumps(payload)), "fake-model"

    monkeypatch.setattr(ai, "_call_llm_rest", fake)


def _no_llm(monkeypatch, err="HTTP 429 from m1: quota"):
    async def none(*a, **k):
        return None, "limit-fallback"

    monkeypatch.setattr(ai, "_call_llm_rest", none)
    monkeypatch.setattr(ai, "_LAST_AI_ERROR", err)


def run(coro):
    return asyncio.run(coro)


def test_explain_has_mnemonic_diagram_and_text(fake_cache, monkeypatch):
    _llm(monkeypatch, {
        "simple_explanation": "A stack is LIFO.", "analogy": "plates", "key_points": ["a"],
        "mnemonic": {"phrase": "LIFO", "decodes": "Last In First Out"},
        "diagram": {"title": "t", "mermaid": "```mermaid\nflowchart TD\n A[Push] --> B[Pop]\n```"},
    })
    r = run(ai.explain_module_concept(None, "p", True, 2, "Stack", "notes"))
    assert r["ai_used"] and r["sections"]["diagram"]["mermaid"].startswith("flowchart TD")
    assert "Memory trick" in r["explanation"]


def test_bad_diagram_is_dropped(fake_cache, monkeypatch):
    _llm(monkeypatch, {"simple_explanation": "x", "diagram": {"mermaid": "<script>alert(1)</script>"}})
    r = run(ai.explain_module_concept(None, "p", True, 2, "Stack", "notes"))
    assert r["sections"]["diagram"]["mermaid"] == ""


def test_doubt_mode_and_failure_is_reported(fake_cache, monkeypatch):
    _llm(monkeypatch, {"direct_answer": "Pop removes the top item.", "simple_explanation": "..."})
    d = run(ai.explain_module_concept(None, "p", True, 0, "what is pop?", "n", mode="doubt"))
    assert d["source"] == "from your subject notes" and d["sections"]["direct_answer"]
    _no_llm(monkeypatch)
    r = run(ai.explain_module_concept(None, "p", True, 2, "Tree", "zz"))
    assert not r["ai_used"] and "429" in r["fallback_reason"]


def test_flashcards_mixed_types_and_real_fallback(fake_cache, monkeypatch):
    _llm(monkeypatch, {"summary": "s", "flashcards": [
        {"card_type": "cloze", "front": "A stack follows _____ order", "back": "LIFO", "mnemonic": "m", "topic": "Stack"},
        {"front": "x", "back": "too short front is dropped"},
    ]})
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)  # pytest sets it, which skips AI by design: this test fakes the model
    r = run(ai.generate_module_flashcards(None, True, 1, 1, "DS", ["Stack"], "A stack follows last in first out order always.", count=5))
    assert r["ai_used"] and len(r["flashcards"]) == 1 and r["flashcards"][0]["tip"] == "m"
    _no_llm(monkeypatch)
    r = run(ai.generate_module_flashcards(None, True, 2, 1, "DS", ["Stack"], "A stack follows last in first out order always. A queue uses first in first out.", count=3))
    assert not r["ai_used"] and "_____" in r["flashcards"][0]["front"] and r["fallback_reason"]


def test_ai_mock_paper_parses_and_filters(fake_cache, monkeypatch):
    _llm(monkeypatch, {"modules": [
        {"module_number": 1, "choices": [
            {"parts": [{"text": "Explain the stack ADT with a diagram", "marks": 10, "topic": "Stack"}]},
            {"parts": [{"text": "short", "marks": 5}]},
        ]},
        {"module_number": 9, "choices": []},
    ]})
    r = run(ai.generate_ai_mock_paper(None, True, "21CS32", "DSA", [{"number": 1, "title": "Stacks", "topics": []}], [], [1, 2]))
    assert r["ok"] and list(r["modules"]) == [1] and len(r["modules"][1]) == 1
    _no_llm(monkeypatch)
    r = run(ai.generate_ai_mock_paper(None, True, "NEW", "X", [], [], [1], refresh=True))
    assert not r["ok"] and r["reason"]


def test_recommendations_refresh_weekly(fake_cache, monkeypatch):
    courses = {"ai_summary": "SQL first.", "suggested_courses": [
        {"title": "SQL Basics", "platform": "Kaggle", "url": "https://kaggle.com/learn/sql", "skill_name": "SQL", "why": "w"}]}

    async def grounded(prompt, **k):
        return json.dumps(courses), "g-model"

    monkeypatch.setattr(ai, "_call_gemini_rest", grounded)
    # tests run with PYTEST_CURRENT_TEST set, which skips AI by design: clear it for this check
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    cc = [{"id": 1, "title": "t", "platform": "p", "skill_name": "SQL", "level": 1, "duration_hours": 3, "start_date": None}]
    args = (None, "p", True, ["Data Analyst"], [{"name": "Python"}], ["SQL"], cc)
    r = run(ai.recommend_courses_with_ai(*args, "2026-12-04"))
    assert r["ai_used"] and r["web_checked"] and r["suggested_courses"][0]["url"] == "https://kaggle.com/learn/sql"
    n = len(fake_cache)
    run(ai.recommend_courses_with_ai(*args, "2026-12-05"))  # same week: cached
    assert len(fake_cache) == n
    run(ai.recommend_courses_with_ai(*args, "2026-12-15"))  # next week: fresh
    assert len(fake_cache) == n + 1


def test_relevant_note_selection():
    big = "\n\n".join(f"Paragraph {i} about topic{i} " + "filler " * 100 for i in range(40)) + "\n\nDeadlock avoidance uses the banker algorithm."
    sel = ai.select_relevant_note_text(big, "explain banker algorithm")
    assert "banker" in sel and len(sel) <= 5500
