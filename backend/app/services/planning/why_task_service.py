"""'Why this task' (feature 51): shows the explanation stored when the task was planned."""
import uuid

from sqlalchemy.orm import Session

from app.models.planning.task import Task


def why(db: Session, user_id: uuid.UUID, task_id: uuid.UUID) -> dict | None:
    task = db.get(Task, task_id)
    if task is None or task.user_id != user_id:
        return None
    if task.why:
        return task.why
    return {"summary": "No explanation was stored for this task.", "parts": []}
