import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.student.user import AuthSession, User, utcnow
from app.schemas.student.auth import RegisterIn


class DuplicateAccount(Exception):
    def __init__(self, field: str):
        self.field = field  # "email" or "usn"


def _aware(dt: datetime) -> datetime:
    # SQLite returns naive datetimes; Postgres returns aware ones.
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def register_user(db: Session, data: RegisterIn) -> User:
    if db.scalar(select(User.id).where(User.email == data.email)):
        raise DuplicateAccount("email")
    if data.usn and db.scalar(select(User.id).where(User.usn == data.usn)):
        raise DuplicateAccount("usn")
    user = User(name=data.name, email=data.email, usn=data.usn, password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # two sign-ups raced past the checks above
        db.rollback()
        raise DuplicateAccount("email") from None
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        verify_password(password, DUMMY_HASH)  # keep timing the same for unknown emails
        return None
    return user if verify_password(password, user.password_hash) else None


def start_session(db: Session, user: User) -> tuple[str, int]:
    now = utcnow()
    expires_at = now + timedelta(minutes=settings.access_token_minutes)
    # Drop this user's expired rows so the table stays small on the free Neon plan.
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at < now))
    session = AuthSession(id=uuid.uuid4(), user_id=user.id, expires_at=expires_at)
    db.add(session)
    db.commit()
    return create_access_token(user.id, session.id, expires_at), settings.access_token_minutes * 60


def resolve_token(db: Session, token: str) -> tuple[User, AuthSession] | None:
    claims = decode_access_token(token)
    if claims is None:
        return None
    try:
        user_id, session_id = uuid.UUID(claims["sub"]), uuid.UUID(claims["jti"])
    except ValueError:
        return None
    session = db.get(AuthSession, session_id)
    if session is None or session.user_id != user_id or session.revoked_at is not None:
        return None
    if _aware(session.expires_at) <= utcnow():
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return user, session


def revoke_session(db: Session, session: AuthSession) -> None:
    session.revoked_at = utcnow()
    db.add(session)
    db.commit()


def save_consent(db: Session, user: User, gemini_allowed: bool) -> None:
    user.consent_answered = True
    user.gemini_allowed = gemini_allowed
    db.add(user)
    db.commit()
