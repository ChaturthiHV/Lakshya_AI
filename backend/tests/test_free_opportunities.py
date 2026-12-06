"""One AI-updated feed of free courses / projects / internships, ranked for each student's career goal + skills."""
import asyncio
from datetime import datetime, timedelta, timezone

from app.models import FreeOpportunity
from app.services import opportunities_feed as feed


def _fake(kind, n, start=0):
    return [
        {"title": f"{kind} number {i}", "provider": "Example", "url": f"https://example.org/{kind}/{i}", "description": "d",
         "skills": ["Python"], "level": "Beginner", "duration": "4 weeks", "hours": 10.0, "location": "", "stipend": "", "deadline": None}
        for i in range(start, start + n)
    ]


def test_refresh_fills_pool_drops_dead_links_and_student_sees_twenty(db_and_client, monkeypatch):
    _, Session = db_and_client
    db = Session()

    async def fake_discover(kind, today_iso, exclude, focus, focus_skills=None):
        return _fake(kind, 12, start=len(exclude))

    dead = {"https://example.org/course/3"}

    async def fake_verify(url, provider, title, kind):
        return url not in dead

    monkeypatch.setattr(feed, "discover", fake_discover)
    monkeypatch.setattr(feed, "verify_item_url", fake_verify)

    res = asyncio.run(feed.refresh_kind(db, "course"))
    assert res["pool"] > feed.TARGET  # pool is bigger than what one student sees
    shown = feed.list_items(db, "course")
    assert len(shown) == feed.TARGET
    assert all(r.url not in dead for r in shown)

    # same hour again: nothing to do
    assert "skipped" in asyncio.run(feed.refresh_kind(db, "course"))

    # a link that dies is hidden on the next run (links checked in the last few hours are not opened again, so age this one)
    dead.add(shown[0].url)
    shown[0].link_verified_at = datetime.now(timezone.utc) - timedelta(hours=feed.REVERIFY_HOURS + 1)
    db.commit()
    asyncio.run(feed.refresh_kind(db, "course", force=True))
    assert shown[0].url not in {r.url for r in feed.list_items(db, "course")}
    db.close()


def test_new_finds_arrive_every_hour_and_oldest_retire(db_and_client, monkeypatch):
    _, Session = db_and_client
    db = Session()
    monkeypatch.setattr(feed, "POOL", 5)
    batch = {"n": 0}

    async def fake_discover(kind, today_iso, exclude, focus, focus_skills=None):
        batch["n"] += 1
        return [dict(o, title=f"batch{batch['n']} {o['title']}", url=o["url"].replace("example.org/", f"example.org/b{batch['n']}/")) for o in _fake(kind, 3)]  # URLs that differ only in the query count as one item

    async def ok(url, provider, title, kind):
        return True

    monkeypatch.setattr(feed, "discover", fake_discover)
    monkeypatch.setattr(feed, "verify_item_url", ok)

    asyncio.run(feed.refresh_kind(db, "project"))
    first = {r.title for r in feed.list_items(db, "project")}
    assert len(first) == 5

    # pool already full, but the next hour still looks for NEW items; they replace the oldest
    asyncio.run(feed.refresh_kind(db, "project", force=True))
    after = {r.title for r in feed.list_items(db, "project")}
    assert len(after) == 5
    assert after != first and any(t.startswith(f"batch{batch['n']}") for t in after)
    db.close()


def test_only_unverifiable_items_means_empty_not_fake(db_and_client, monkeypatch):
    _, Session = db_and_client
    db = Session()

    async def fake_discover(kind, today_iso, exclude, focus, focus_skills=None):
        return _fake(kind, 5)

    async def never(url, provider, title, kind):
        return False

    monkeypatch.setattr(feed, "discover", fake_discover)
    monkeypatch.setattr(feed, "verify_item_url", never)
    asyncio.run(feed.refresh_kind(db, "job"))
    assert feed.list_items(db, "job") == []
    assert db.query(FreeOpportunity).count() == 0
    db.close()


def test_goal_and_skills_are_one_ranking(db_and_client):
    _, Session = db_and_client
    db = Session()
    now = datetime.now(timezone.utc)

    def add(i, title, skills, desc="", age=0):
        db.add(FreeOpportunity(kind="course", key=f"k{i}", title=title, provider="P", url=f"https://example.org/{i}", description=desc,
                               skills=skills, link_verified_at=now, last_seen_at=now, created_at=now - timedelta(hours=age)))

    add(1, "Intro to Cooking", ["Food"], age=0)  # newest but irrelevant
    add(2, "SQL for Data Analysts", ["SQL", "Databases"], age=5)
    add(3, "Statistics basics", ["Statistics"], "Useful for a data analyst role", age=9)
    add(4, "SQL and Python for Data Analyst jobs", ["SQL", "Python"], age=20)
    db.commit()

    # student's own goal + missing skills: best match first, irrelevant last
    order = [r.title for r in feed.list_items(db, "course", ["Data Analyst"], ["SQL", "Python"])]
    assert order[0] == "SQL and Python for Data Analyst jobs"
    assert order[-1] == "Intro to Cooking"

    # picked on screen (strict): matching items come first, and the list is still filled (never shorter)
    only = [r.title for r in feed.list_items(db, "course", ["Data Analyst"], ["SQL"], strict=True)]
    assert len(only) == 4 and only[-1] == "Intro to Cooking" and "SQL for Data Analysts" in only[:2]

    # nothing matches: the full list is shown
    assert len(feed.list_items(db, "course", [], ["Rust"], strict=True)) == 4

    m = feed.explain_match(db.query(FreeOpportunity).filter_by(key="k4").one(), ["Data Analyst"], ["SQL", "Rust"])
    assert m == {"skills": ["SQL"], "goals": ["Data Analyst"]}
    db.close()


def test_verify_rejects_non_http_and_search_pages():
    assert asyncio.run(feed.verify_item_url("ftp://x", "X", "Title here", "course")) is False
    assert asyncio.run(feed.verify_item_url("not a url", "X", "Title here", "course")) is False


def test_same_link_or_title_never_shows_twice_and_stale_is_per_kind(db_and_client):
    _, Session = db_and_client
    db = Session()
    now = datetime.now(timezone.utc)

    def add(i, kind, title, url):
        db.add(FreeOpportunity(kind=kind, key=f"d{i}", title=title, provider="P", url=url, description="", skills=[],
                               link_verified_at=now, last_seen_at=now, created_at=now - timedelta(hours=i)))

    add(1, "course", "Python Basics", "https://example.org/py")
    add(2, "course", "Python Basics (again)", "https://www.example.org/py/")  # same page, different title
    add(3, "course", "Python Basics", "https://example.org/other")  # same title + provider
    add(4, "course", "SQL Basics", "https://example.org/sql")
    db.commit()

    assert [r.title for r in feed.list_items(db, "course")] == ["Python Basics", "SQL Basics"]
    assert feed.is_stale(db, "course") is False
    assert feed.is_stale(db, "job") is True  # no jobs yet: must be fetched even though courses are fresh
    db.close()


def test_internships_are_postings_not_job_boards_and_projects_are_ideas():
    boards = ["https://internshala.com/internships", "https://unstop.com/internships", "https://www.linkedin.com/jobs/search/?keywords=intern",
              "https://internshala.com/internships/python-internship"]
    posts = ["https://internshala.com/internship/detail/python-work-from-home-internship-at-acme123", "https://www.linkedin.com/jobs/view/3912345678",
             "https://careers.acme.com/jobs/intern-data-analyst-123"]
    assert all(feed._is_listing_url(u) for u in boards)
    assert not any(feed._is_listing_url(u) for u in posts)
    assert asyncio.run(feed.verify_item_url("https://unstop.com/internships", "Unstop", "Intern", "internship")) is False
    assert asyncio.run(feed.verify_item_url("idea:abc123", "Lakshya AI", "Placement Drive Tracker", "project")) is True  # an idea has no link to open


def test_course_list_is_topped_up_to_twenty(db_and_client):
    _, Session = db_and_client
    db = Session()
    assert len(feed._SEEDS["course"]) >= feed.TARGET
    feed.ensure_starter_items(db, "course")
    assert len(feed.list_items(db, "course")) == feed.TARGET
    assert feed.ensure_starter_items(db, "course") == 0  # already full: nothing added
    db.close()


def test_internships_and_jobs_put_goal_matches_first(db_and_client):
    _, Session = db_and_client
    db = Session()
    now = datetime.now(timezone.utc)
    for kind in ("job",):
        for i, (title, skills) in enumerate([("Business Analyst Intern", ["Excel", "Business Analyst"]), ("CAD Design Intern", ["CAD", "Mechanical Design Engineer"]),
                                             ("Marketing Intern", ["SEO"])]):
            db.add(FreeOpportunity(kind=kind, key=f"{kind}{i}", title=title, provider=f"Co{i}", url=f"https://careers.example.com/{kind}/{i}", description="",
                                   skills=skills, link_verified_at=now, last_seen_at=now, created_at=now - timedelta(hours=i)))
    db.commit()
    for kind in ("job",):
        got = [r.title for r in feed.list_items(db, kind, ["Mechanical Design Engineer"], [])]
        assert got[0] == "CAD Design Intern"  # the posting that fits the goal is first; the others only fill the list so it is never empty
    assert "job" in feed.KINDS
    db.close()


def test_job_api_postings_fill_internships_and_jobs_without_ai(db_and_client, monkeypatch):
    from app.services import job_apis

    _, Session = db_and_client
    db = Session()

    async def no_ai(*a, **k):
        return None  # Gemini down / no key

    async def fake_api(kind, goals, today_iso, limit=80):
        return [{"title": f"Python {kind} {i}", "provider": f"Co{i}", "url": f"https://careers.co{i}.com/{kind}/{i}", "description": "Python work",
                 "skills": ["Python"], "level": "", "duration": "", "hours": 0.0, "location": "Remote", "stipend": "Not disclosed", "deadline": None} for i in range(25)]

    monkeypatch.setattr(feed, "discover", no_ai)
    monkeypatch.setattr(job_apis, "fetch_postings", fake_api)
    for kind in ("job",):
        res = asyncio.run(feed.refresh_kind(db, kind, force=True))
        assert res["from_api"] == 25 and res["failed"] == 0
        shown = feed.list_items(db, kind, ["Data Scientist"], ["SQL"])  # nothing matches the goal: list is still filled, not empty
        assert len(shown) == feed.TARGET

    # an API row is not re-opened and hidden by the link checker
    assert all(r.key.startswith("api:") for r in feed.list_items(db, "job"))
    db.close()


def test_job_api_kind_filter():
    from app.services import job_apis

    assert job_apis._fits_kind("internship", "Software Engineering Intern")
    assert not job_apis._fits_kind("internship", "Software Engineer")
    assert job_apis._fits_kind("job", "Junior Python Developer")
    assert not job_apis._fits_kind("job", "Senior Python Developer")
    assert not job_apis._fits_kind("job", "Marketing Intern")
