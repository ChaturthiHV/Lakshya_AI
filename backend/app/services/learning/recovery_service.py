"""Missed-task recovery messages (feature 55, optional). A template written from real data always works;
Gemini only rewords it when the student allowed Gemini."""
from sqlalchemy.orm import Session

from app.core import gemini
from app.core.config import today_local
from app.models.student.user import User
from app.services.planning import public as planning


def _template(missed: list[dict], carried_minutes: int) -> str:
    if not missed:
        return "You have no missed tasks in the last few days. Keep going at your own pace."
    n = len(missed)
    names = ", ".join(sorted({m["title"] for m in missed})[:3])
    return (
        f"You missed {n} task{'s' if n != 1 else ''} recently ({names}). That happens. "
        f"Your plan already moved about {carried_minutes} minutes of that work into the free time this week. "
        "If today feels heavy, switch on minimum plan mode and do only the essentials."
    )


def recovery_message(db: Session, user: User) -> dict:
    missed = planning.get_recent_missed(db, user.id, today_local(), days=3)
    text = _template(missed, sum(m["minutes"] for m in missed))
    if missed and user.gemini_allowed and gemini.gemini_configured():
        try:
            reworded = gemini.generate_text(
                "Reword this short message to a student so it sounds warm and calm. Keep every fact and number. "
                "At most 60 words. Output only the message.",
                [{"role": "user", "text": text}],
            )
            return {"message": reworded, "source": "gemini"}
        except gemini.GeminiUnavailable:
            pass
    return {"message": text, "source": "template"}
