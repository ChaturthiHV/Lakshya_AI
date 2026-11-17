from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_session, get_current_user
from app.core.security import client_ip, login_email_limiter, login_ip_limiter, register_limiter
from app.models.student.user import AuthSession, User
from app.schemas.student.auth import LoginIn, MeOut, RegisterIn, RegisterOut, TokenOut
from app.services.student import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _too_many(wait: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many attempts. Please wait a few minutes and try again.",
        headers={"Retry-After": str(wait)},
    )


@router.post("/register", response_model=RegisterOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    ip = f"ip:{client_ip(request)}"
    wait = register_limiter.blocked_for(ip)
    if wait:
        raise _too_many(wait)
    register_limiter.hit(ip)
    try:
        user = auth_service.register_user(db, body)
    except auth_service.DuplicateAccount as e:
        what = "email" if e.field == "email" else "USN"
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"An account with this {what} already exists.")
    return user


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    email_key, ip_key = f"email:{email}", f"ip:{client_ip(request)}"
    wait = max(login_email_limiter.blocked_for(email_key), login_ip_limiter.blocked_for(ip_key))
    if wait:
        raise _too_many(wait)

    user = auth_service.authenticate(db, email, body.password)
    if user is None:
        login_email_limiter.hit(email_key)
        login_ip_limiter.hit(ip_key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is disabled.")

    login_email_limiter.reset(email_key)
    token, expires_in = auth_service.start_session(db, user)
    return TokenOut(access_token=token, expires_in=expires_in)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(session: tuple[User, AuthSession] = Depends(get_current_session), db: Session = Depends(get_db)):
    auth_service.revoke_session(db, session[1])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user)):
    return user
