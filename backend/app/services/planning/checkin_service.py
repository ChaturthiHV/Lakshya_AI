"""Task check-in (feature D). 'missed' and 'partly' trigger rescheduling so the work is not lost."""
import uuid

from sqlalchemy.orm import Session

from app.core.config import today_local
from app.models.planning.checkin import Checkin
from app.models.planning.task import Task


class CheckinError(Exception):
    pass


def check_in(db: Session, user_id: uuid.UUID, task_id: uuid.UUID, status: str) -> dict:
    task = db.get(Task, task_id)
    if task is None or task.user_id != user_id:
        raise CheckinError("This task was not found.")
    if task.kind == "buffer":
        raise CheckinError("Buffer time cannot be checked in.")
    today = today_local()
    if task.day > today:
        raise CheckinError("You can check in a task on its day or later.")
    task.status = status
    db.add(Checkin(task_id=task.task_id, user_id=user_id, status=status))
    db.commit()
    if status in ("missed", "partly"):
        from app.services.planning import reschedule_service

        reschedule_service.reschedule_user(db, user_id, today)
    return {"task_id": task.task_id, "status": task.status}
