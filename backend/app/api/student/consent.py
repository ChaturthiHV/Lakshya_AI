from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.student.auth import ConsentIn, ConsentOut
from app.services.student import auth_service

router = APIRouter(prefix="/consent", tags=["consent"])


@router.get("", response_model=ConsentOut)
def get_consent(_: User = Depends(get_current_user)):
    try:
        return ConsentOut(text=settings.consent_file.read_text(encoding="utf-8"))
    except OSError:
        raise HTTPException(status_code=500, detail="The consent text is missing on the server.")


@router.post("", status_code=status.HTTP_204_NO_CONTENT)
def save_consent(body: ConsentIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_service.save_consent(db, user, body.gemini_allowed)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
