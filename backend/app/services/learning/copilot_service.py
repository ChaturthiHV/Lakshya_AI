"""Conversational copilot (feature 52), grounded in pseudonymous data (feature 53)."""
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import gemini
from app.core.security import RateLimiter
from app.models.learning.copilot_message import CopilotMessage
from app.models.student.user import User
from app.services.learning import context_builder

HISTORY_SENT = 10  # last N messages go back to Gemini
HISTORY_SHOWN = 50
MAX_CHARS = 1000

# Named assumption: protects the free Gemini quota.
chat_limiter = RateLimiter(max_hits=20, window_seconds=600)

SYSTEM = (
    "You are Lakshya's study copilot for an engineering student in India (VTU). Answer briefly and kindly. "
    "Use only the JSON study data below. If something is not in it, say you do not have that information. "
    "Do not invent exam dates, marks or attendance. Do not ask for or repeat personal details such as a name, "
    "email or USN. Suggest concrete next steps the plan already supports (check in a task, minimum plan mode, "
    "regenerate the plan).\nSTUDY DATA:\n{context}"
)


class RateLimited(Exception):
    def __init__(self, wait: int):
        self.wait = wait


def history(db: Session, user: User) -> list[dict]:
    rows = list(
        db.scalars(select(CopilotMessage).where(CopilotMessage.user_id == user.id).order_by(CopilotMessage.created_at.desc()).limit(HISTORY_SHOWN))
    )
    return [{"role": m.role, "content": m.content} for m in reversed(rows)]


def chat(db: Session, user: User, message: str) -> str:
    gemini.require_gemini(user)
    key = f"copilot:{user.id}"
    wait = chat_limiter.blocked_for(key)
    if wait:
        raise RateLimited(wait)

    clean = context_builder.scrub(message.strip()[:MAX_CHARS], user)
    context = context_builder.build_context(db, user.id)
    past = history(db, user)[-HISTORY_SENT:]
    contents = [{"role": "user" if m["role"] == "user" else "model", "text": m["content"]} for m in past]
    contents.append({"role": "user", "text": clean})

    chat_limiter.hit(key)
    reply = gemini.generate_text(SYSTEM.format(context=json.dumps(context, ensure_ascii=False)), contents)  # may raise
    db.add(CopilotMessage(user_id=user.id, role="user", content=clean))
    db.add(CopilotMessage(user_id=user.id, role="assistant", content=reply))
    db.commit()
    return reply
