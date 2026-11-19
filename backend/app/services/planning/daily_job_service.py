"""Daily job (called by /jobs/daily): reschedule, snapshot, reminders. Safe to run twice on the same day."""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import today_local
from app.services.planning import progress_service, reminder_service, reschedule_service, roadmap_service
from app.services.student import public as student

log = logging.getLogger("lakshya.daily_job")


def run_daily(db: Session) -> dict:
    today = today_local()
    summary = {"date": today.isoformat(), "students": 0, "processed": 0, "skipped": 0, "errors": 0, "reminders": 0}
    for uid in student.list_active_student_ids(db):
        summary["students"] += 1
        try:
            setting = roadmap_service.get_setting(db, uid)
            if setting.last_job_date == today:
                summary["skipped"] += 1
                continue
            reschedule_service.reschedule_user(db, uid, today)
            progress_service.write_snapshot(db, uid, today - timedelta(days=1))
            summary["reminders"] += reminder_service.generate_for_user(db, uid, today)
            setting.last_job_date = today
            db.commit()
            summary["processed"] += 1
        except Exception:  # one student's failure must not stop the others
            db.rollback()
            summary["errors"] += 1
            log.exception("daily job failed for one student")
    return summary
