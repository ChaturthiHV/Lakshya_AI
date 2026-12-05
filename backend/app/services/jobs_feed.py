"""Adzuna off-campus job feed sync and Google Drive / YouTube / Course link checker."""
from __future__ import annotations

import asyncio
import hashlib
import re
from urllib.parse import urlparse
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..models import CareerGoal, Course, JobFeedSettings, NoteResource, OffCampusOpening, StudentProfile, YouTubeLink
from .ai_service import _get_cached, _hash_input, _save_cache, discover_openings_online, get_last_ai_error
from .parsers import build_drive_urls
from .scheduler import today_ist


async def check_single_url(url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.head(url)
            if resp.status_code in (405, 403):
                resp = await client.get(url)
            return resp.status_code < 400
    except Exception:
        return False


async def run_link_checker(db: Session) -> dict[str, Any]:
    """Check Drive notes, YouTube links, and Course URLs; flag broken ones (PDF AD16)."""
    now = datetime.now(timezone.utc)
    broken: list[dict[str, Any]] = []
    checked = 0

    for note in db.query(NoteResource).filter(NoteResource.is_deleted == False).all():
        urls = build_drive_urls(note.drive_file_id)
        ok = await check_single_url(urls["preview_url"])
        note.link_healthy = ok
        note.last_checked_at = now
        checked += 1
        if not ok:
            broken.append({"type": "note", "id": note.id, "title": note.title})

    for yt in db.query(YouTubeLink).filter(YouTubeLink.is_deleted == False).all():
        ok = await check_single_url(f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={yt.video_id}&format=json")
        yt.link_healthy = ok
        checked += 1
        if not ok:
            broken.append({"type": "youtube", "id": yt.id, "title": yt.title})

    for course in db.query(Course).filter(Course.is_deleted == False).all():
        ok = await check_single_url(course.url)
        course.link_healthy = ok
        checked += 1
        if not ok:
            broken.append({"type": "course", "id": course.id, "title": course.title})

    ai_rows = db.query(OffCampusOpening).filter(OffCampusOpening.source == "ai", OffCampusOpening.is_deleted == False).all()  # noqa: E712
    for row, ok in zip(ai_rows, await asyncio.gather(*[verify_opening_url(r.url, r.company) for r in ai_rows])):
        checked += 1
        if ok:
            row.link_verified_at = now
        else:
            row.status = "Hidden"  # dead or wrong link: never show it to students
            broken.append({"type": "opening", "id": row.id, "title": f"{row.company}: {row.title}"})

    db.commit()
    return {"checked": checked, "broken_count": len(broken), "broken": broken}


async def sync_adzuna_jobs(db: Session) -> dict[str, Any]:
    """Daily fetch of off-campus openings from Adzuna free API (1 fetch per goal per day)."""
    settings = get_settings()
    cfg = db.query(JobFeedSettings).first()
    if not cfg:
        cfg = JobFeedSettings()
        db.add(cfg)
        db.commit()
        db.refresh(cfg)

    month_key = datetime.now(timezone.utc).strftime("%Y-%m")
    if cfg.month_key != month_key:
        cfg.month_key = month_key
        cfg.calls_used_this_month = 0

    if not settings.adzuna_app_id or not settings.adzuna_app_key:
        return {
            "fetched": 0,
            "note": "ADZUNA_APP_ID/KEY not configured; keeping admin and seeded openings.",
            "calls_remaining": max(0, settings.adzuna_monthly_limit - cfg.calls_used_this_month),
        }

    added = 0
    for goal in cfg.goals:
        if cfg.calls_used_this_month >= settings.adzuna_monthly_limit:
            break
        url = f"https://api.adzuna.com/v1/api/jobs/{settings.adzuna_country}/search/1"
        params = {
            "app_id": settings.adzuna_app_id,
            "app_key": settings.adzuna_app_key,
            "results_per_page": 10,
            "what": f"{goal} fresher",
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(url, params=params)
            cfg.calls_used_this_month += 1
            if resp.status_code != 200:
                continue
            for item in resp.json().get("results", []):
                ext_id = str(item.get("id", ""))
                exists = db.query(OffCampusOpening).filter(OffCampusOpening.external_id == ext_id).first()
                if exists:
                    continue
                s_min = item.get("salary_min")
                s_max = item.get("salary_max")
                if s_min and s_max:
                    sal = f"₹{int(s_min)//1000}k - ₹{int(s_max)//1000}k"
                elif s_min:
                    sal = f"₹{int(s_min)//1000}k+"
                else:
                    sal = "Not listed"
                db.add(
                    OffCampusOpening(
                        source="adzuna",
                        external_id=ext_id,
                        title=item.get("title", "Opening")[:190],
                        company=(item.get("company") or {}).get("display_name", "Company")[:150],
                        location=(item.get("location") or {}).get("display_name", "India")[:150],
                        salary_display=sal,
                        url=item.get("redirect_url", ""),
                        description=item.get("description", "")[:2500],
                        status="Published",
                    )
                )
                added += 1
        except Exception:
            continue

    cfg.last_fetch_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "fetched": added,
        "calls_used_this_month": cfg.calls_used_this_month,
        "calls_remaining": max(0, settings.adzuna_monthly_limit - cfg.calls_used_this_month),
    }


def goals_in_use(db: Session) -> list[CareerGoal]:
    """Career goals that at least one student has picked (so we only search what is needed)."""
    ids: set[int] = set()
    for prof in db.query(StudentProfile).all():
        ids.update(int(i) for i in (prof.career_goal_ids or []) if i)
        if prof.career_goal_id:
            ids.add(prof.career_goal_id)
    if not ids:
        return []
    return db.query(CareerGoal).filter(CareerGoal.id.in_(ids), CareerGoal.is_deleted == False).all()  # noqa: E712


_BOARD_HOSTS = ("linkedin.", "naukri.", "indeed.", "glassdoor.", "foundit.", "instahyre.", "wellfound.", "internshala.", "cutshort.", "unstop.", "hirist.", "apna.")
_BROWSER_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}


def _company_token(company: str) -> str:
    words = re.findall(r"[a-z0-9]+", company.lower())
    words = [w for w in words if w not in {"pvt", "ltd", "limited", "private", "inc", "llp", "technologies", "technology", "solutions", "india", "the"}] or words
    return (words[0] if words else "")[:14]


async def verify_opening_url(url: str, company: str) -> bool:
    """True only if the link opens and plainly belongs to this company.

    Rejects dead links (404/410/5xx/unreachable) and pages that never mention the company, which is how a
    made-up link usually fails. Job boards that block bots (403/999) are accepted only when it is a known board."""
    if not url.startswith("http"):
        return False
    token = _company_token(company)
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers=_BROWSER_UA) as client:
            resp = await client.get(url)
    except Exception:
        return False
    host = urlparse(str(resp.url)).netloc.lower()
    if resp.status_code in (401, 403, 429, 999):
        return any(b in host for b in _BOARD_HOSTS) or (bool(token) and token in host)
    if resp.status_code >= 400:
        return False
    if token and token in host:
        return True
    body = resp.text[:600000].lower()
    return bool(token) and token in body


async def verify_many(found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sem = asyncio.Semaphore(6)

    async def _one(o: dict[str, Any]) -> bool:
        async with sem:
            return await verify_opening_url(o["url"], o["company"])

    flags = await asyncio.gather(*[_one(o) for o in found])
    return [o for o, ok in zip(found, flags) if ok]


def _upsert_openings(db: Session, goal_id: int, found: list[dict[str, Any]]) -> tuple[int, int]:
    added = updated = 0
    for o in found:
        ext = hashlib.sha1(f"{o['company'].lower()}|{o['title'].lower()}|{goal_id}".encode()).hexdigest()[:40]
        row = db.query(OffCampusOpening).filter(OffCampusOpening.external_id == ext).first()
        if row:
            before = (row.salary_display, row.interview_date, row.closing_date, row.url, row.description)
            row.salary_display, row.interview_date, row.closing_date = o["package"], o["interview_date"], o["closing_date"]
            row.url, row.description, row.location = o["url"], o["description"] or row.description, o["location"]
            row.skills_text, row.link_verified_at = o.get("skills", []), datetime.now(timezone.utc)
            row.is_deleted, row.status = False, "Published"
            if before != (row.salary_display, row.interview_date, row.closing_date, row.url, row.description):
                updated += 1
        else:
            db.add(OffCampusOpening(
                source="ai", external_id=ext, goal_id=goal_id, title=o["title"], company=o["company"],
                location=o["location"], salary_display=o["package"], url=o["url"], description=o["description"],
                closing_date=o["closing_date"], interview_date=o["interview_date"], skills_text=o.get("skills", []),
                link_verified_at=datetime.now(timezone.utc), status="Published",
            ))
            added += 1
    db.commit()
    return added, updated


MIN_COMPANIES = 10


async def sync_ai_openings(
    db: Session,
    goals: list[CareerGoal],
    force: bool = False,
    skills: list[str] | None = None,
    skills_key: str = "",
    period: str = "day",
) -> dict[str, Any]:
    """AI + web search for real off-campus openings per career goal (10-15 companies each). New ones are added, known
    ones are updated (package, interview date, closing date, JD). Each goal is searched at most once a day unless forced.
    When `skills` (what the student already knows) is given, an extra skills-based search runs once a day per student."""
    today_iso = today_ist().isoformat()
    # period="hour": each goal is searched again every hour (the hourly cron); "day": once a day (student button)
    period_key = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H") if period == "hour" else today_iso
    added = updated = searched = failed = 0
    for goal in goals:
        for kind in ("goal", "skills"):
            if kind == "skills" and not skills:
                continue
            marker = _hash_input("openings_day", period_key, f"{goal.id}:{kind}:{skills_key if kind == 'skills' else ''}")
            if not force and _get_cached(db, marker):
                continue
            found = await discover_openings_online(goal.name, today_iso, skills=skills if kind == "skills" else None)
            if found is None:  # AI/search unavailable: don't mark the day as done, try again later
                failed += 1
                continue
            found = await verify_many(found)  # keep only links that really open and belong to the company
            if len(found) < MIN_COMPANIES:  # too short a list: widen to closely related entry-level roles
                more = await discover_openings_online(goal.name, today_iso, skills=skills, broaden=True) or []
                have = {(f["company"].lower(), f["title"].lower()) for f in found}
                more = await verify_many([m for m in more if (m["company"].lower(), m["title"].lower()) not in have])
                found += more
            searched += 1
            a, u = _upsert_openings(db, goal.id, found[:15])
            added, updated = added + a, updated + u
            _save_cache(db, marker, "openings_day", today_iso, marker, {"count": len(found)}, "marker")
    return {
        "goals_searched": searched, "added": added, "updated": updated,
        "failed": failed, "error": get_last_ai_error() if failed else "",
    }
