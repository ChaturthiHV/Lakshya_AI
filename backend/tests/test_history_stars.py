"""Tests for deleting chat history (single / all) and starred doubts, quiz questions and flashcards."""
from app.api.deps import limiter
from app.models import AIInteractionHistory, QuizAttempt, User


def _login(client, email="ananya@lakshya.edu", password="Student@123"):
    limiter.reset()  # the login rate limiter is process-wide; don't let other tests' logins trip it
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _seed(SessionLocal, email="ananya@lakshya.edu"):
    db = SessionLocal()
    uid = db.query(User).filter(User.email == email).first().id
    for i, feat in enumerate(["doubt_chat", "doubt_chat", "explain", "flashcards"]):
        db.add(AIInteractionHistory(user_id=uid, feature=feat, module_id=1, title=f"t{i}", prompt_text="p", response_text="r"))
    db.add(AIInteractionHistory(user_id=uid, feature="doubt_chat", module_id=2, title="other chapter", prompt_text="p", response_text="r"))
    db.add(QuizAttempt(user_id=uid, quiz_type="chapter_quiz", module_id=1, status="completed", title="q"))
    db.commit()
    db.close()
    return uid


def test_clear_history_scoped_and_keeps_stars(db_and_client):
    client, SessionLocal = db_and_client
    h = _login(client)
    _seed(SessionLocal)

    star = client.post(
        "/api/student/history/starred/toggle",
        headers=h,
        json={"item_type": "doubt", "ref_key": "doubt:1:what is a key", "module_id": 1, "title": "What is a key?", "payload": {"answer": "x"}},
    )
    assert star.json()["starred"] is True

    # Clear only the doubts in chapter 1
    r = client.delete("/api/student/history?feature=doubt_chat&module_id=1", headers=h)
    assert r.json()["ai"] == 2
    left = client.get("/api/student/history?limit=200", headers=h).json()
    assert {x["title"] for x in left["ai_history"]} == {"t2", "t3", "other chapter"}
    assert len(left["quiz_history"]) == 1

    # Clear everything in chapter 1 (AI + quizzes), the other chapter stays
    r = client.delete("/api/student/history?module_id=1", headers=h)
    assert r.json()["quizzes"] == 1
    left = client.get("/api/student/history?limit=200", headers=h).json()
    assert [x["title"] for x in left["ai_history"]] == ["other chapter"]
    assert left["quiz_history"] == []

    # Starred item survives history deletion
    assert len(client.get("/api/student/history/starred", headers=h).json()["items"]) == 1


def test_clear_history_only_touches_own_rows(db_and_client):
    client, SessionLocal = db_and_client
    _seed(SessionLocal)  # ananya's rows
    other = _login(client, "admin@lakshya.edu", "Admin@123")
    r = client.delete("/api/student/history", headers=other)
    assert r.status_code in (200, 403)
    db = SessionLocal()
    assert db.query(AIInteractionHistory).count() == 5
    db.close()


def test_star_toggle_list_filter_and_isolation(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    body = {"item_type": "flashcard", "ref_key": "flashcard:1:what is 1nf", "module_id": 1, "title": "What is 1NF?", "payload": {"front": "a", "back": "b"}}
    assert client.post("/api/student/history/starred/toggle", headers=h, json=body).json()["starred"] is True
    client.post(
        "/api/student/history/starred/toggle",
        headers=h,
        json={"item_type": "quiz_question", "ref_key": "quiz_question:1:q", "module_id": 1, "title": "Q?", "payload": {}},
    )
    keys = client.get("/api/student/history/starred/keys", headers=h).json()["keys"]
    assert set(keys) == {"flashcard:1:what is 1nf", "quiz_question:1:q"}

    only_cards = client.get("/api/student/history/starred?item_type=flashcard", headers=h).json()["items"]
    assert [i["title"] for i in only_cards] == ["What is 1NF?"]

    # Toggling again un-stars
    assert client.post("/api/student/history/starred/toggle", headers=h, json=body).json()["starred"] is False
    assert len(client.get("/api/student/history/starred", headers=h).json()["items"]) == 1

    # Delete by id, and bad type rejected
    sid = client.get("/api/student/history/starred", headers=h).json()["items"][0]["id"]
    client.delete(f"/api/student/history/starred/{sid}", headers=h)
    assert client.get("/api/student/history/starred", headers=h).json()["items"] == []
    bad = client.post("/api/student/history/starred/toggle", headers=h, json={**body, "item_type": "nope"})
    assert bad.status_code == 422
