from sqlalchemy.orm import Session

from app.core.config import today_local
from app.models.student.user import User


def build_dashboard(db: Session, user: User) -> dict:
    from app.services.academics import public as academics
    from app.services.planning import public as planning

    today = today_local()
    tasks = planning.get_tasks_for_day(db, user.id, today)
    risk = planning.get_risk(db, user.id, today)
    return {
        "today": {"date": today.isoformat(), "tasks": [t.as_dict() for t in tasks]},
        "risk": {"status": risk.status, "reasons": risk.reasons},
        "attendance_alerts": [a for a in academics.get_attendance_alerts(db, user.id)],
        "progress": {"completion_rate": planning.get_completion_rate(db, user.id, today)},
    }
