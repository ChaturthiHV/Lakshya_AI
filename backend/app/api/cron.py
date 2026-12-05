"""Scheduled job endpoints triggered by GitHub Actions (daily job fetch, daily reschedule, link checker)."""
from __future__ import annotations

from datetime import timedelta
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import get_db
from ..models import TaskItem
from ..services import opportunities_feed
from ..services.jobs_feed import goals_in_use, run_link_checker, sync_ai_openings
from ..services.scheduler import today_ist

router = APIRouter(prefix="/api/cron", tags=["cron"])


def _verify_cron_secret(x_cron_secret: str = Header(default="")):
    settings = get_settings()
    if x_cron_secret != settings.cron_secret:
        raise HTTPException(status_code=403, detail="Invalid cron secret")


@router.post("/daily-jobs")
async def cron_daily_jobs(_: None = Depends(_verify_cron_secret), db: Session = Depends(get_db)):
    ai = await sync_ai_openings(db, goals_in_use(db))
    return {"ai_openings": ai}


@router.post("/hourly")
async def cron_hourly(_: None = Depends(_verify_cron_secret), db: Session = Depends(get_db)):
    """Every hour: new free courses, project ideas, internships and off-campus jobs for the goals and skills students need, links verified."""
    goal_names, gap_skills = opportunities_feed.pool_focus(db)
    free = await opportunities_feed.refresh_all(db, goal_names, focus_skills=gap_skills)
    return {"free_opportunities": free}


@router.post("/daily-reschedule")
def cron_daily_reschedule(_: None = Depends(_verify_cron_secret), db: Session = Depends(get_db)):
    """Move yesterday's pending/missed tasks into today/tomorrow respecting hard deadlines (B9)."""
    today = today_ist()
    yesterday_iso = (today - timedelta(days=1)).isoformat()
    today_iso = today.isoformat()

    overdue = db.query(TaskItem).filter(
        TaskItem.scheduled_date <= yesterday_iso,
        TaskItem.status.in_(["pending", "missed"]),
        TaskItem.pinned == False,
    ).all()

    moved = 0
    blocked = 0
    for t in overdue:
        if t.hard_deadline and today_iso > t.hard_deadline:
            blocked += 1
            continue
        t.scheduled_date = today_iso
        t.status = "pending"
        moved += 1
    db.commit()
    return {"moved_to_today": moved, "blocked_by_hard_deadline": blocked}


@router.post("/link-checker")
async def cron_link_checker(_: None = Depends(_verify_cron_secret), db: Session = Depends(get_db)):
    return await run_link_checker(db)
