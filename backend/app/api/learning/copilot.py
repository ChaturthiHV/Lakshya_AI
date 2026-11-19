from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core import gemini
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.learning.copilot import ChatIn, ChatOut, HistoryItem
from app.services.learning import copilot_service

router = APIRouter(prefix="/copilot", tags=["copilot"])


@router.post("/chat", response_model=ChatOut)
def chat(body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return {"reply": copilot_service.chat(db, user, body.message)}
    except copilot_service.RateLimited as e:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Please slow down a little.", headers={"Retry-After": str(e.wait)})
    except gemini.GeminiUnavailable as e:
        raise gemini.unavailable_http(e)


@router.get("/history", response_model=list[HistoryItem])
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return copilot_service.history(db, user)
