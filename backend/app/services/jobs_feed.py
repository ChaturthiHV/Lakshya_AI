"""Adzuna off-campus job feed sync and Google Drive / YouTube / Course link checker."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..models import Course, JobFeedSettings, NoteResource, OffCampusOpening, YouTubeLink
from .parsers import build_drive_urls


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
