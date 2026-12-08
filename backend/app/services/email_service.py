"""Registration and password-reset OTPs: generate, store (hashed), email through Brevo, and verify."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import secrets

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..models import EmailOTP

log = logging.getLogger("lakshya.email")
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _hash(email: str, purpose: str, code: str) -> str:
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, f"{email}:{purpose}:{code}".encode(), hashlib.sha256).hexdigest()


def mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    shown = name[:2] if len(name) > 2 else name[:1]
    return f"{shown}{'*' * max(len(name) - len(shown), 2)}@{domain}"


def send_otp_email(to_email: str, to_name: str, code: str, minutes: int, purpose: str = "") -> None:
    """Send the code with Brevo. Without a key: logged in development, an error elsewhere."""
    s = get_settings()
    if not s.brevo_api_key or not s.brevo_sender_email:
        if s.environment.lower() in ("development", "dev", "local", "test"):
            log.warning("BREVO_API_KEY not set - DEV ONLY: OTP for %s is %s", to_email, code)
            print(f"[DEV] Lakshya AI OTP for {to_email}: {code}")
            return
        raise HTTPException(status_code=503, detail="Email service is not configured. Please contact the admin.")
    reset = purpose == "password_reset"
    what = "password reset code" if reset else "verification code"
    ignore = "If you did not ask to change your password, ignore this email: your password stays the same." if reset else "If you did not try to register, ignore this email."
    html = (
        f"<div style='font-family:Arial,sans-serif;max-width:480px;margin:auto'>"
        f"<h2>Lakshya AI</h2><p>Hi {to_name or 'there'},</p>"
        f"<p>Your {what if reset else 'email ' + what} is:</p>"
        f"<p style='font-size:32px;letter-spacing:8px;font-weight:bold'>{code}</p>"
        f"<p>It is valid for {minutes} minutes. {ignore}</p></div>"
    )
    payload = {
        "sender": {"name": s.brevo_sender_name, "email": s.brevo_sender_email},
        "to": [{"email": to_email, "name": to_name or to_email}],
        "subject": f"{code} is your Lakshya AI {what}",
        "htmlContent": html,
        "textContent": f"Your Lakshya AI {what} is {code}. It is valid for {minutes} minutes. {ignore}",
    }
    try:
        r = httpx.post(
            BREVO_URL, json=payload, timeout=15,
            headers={"api-key": s.brevo_api_key, "accept": "application/json", "content-type": "application/json"},
        )
    except httpx.HTTPError as exc:
        log.error("Brevo request failed: %s", exc)
        raise HTTPException(status_code=502, detail="Could not send the email. Please try again.") from exc
    if r.status_code >= 300:
        log.error("Brevo error %s: %s", r.status_code, r.text[:300])
        raise HTTPException(status_code=502, detail="Could not send the email. Please try again.")


def issue_otp(db: Session, email: str, name: str, purpose: str) -> int:
    """Create + email a fresh code. Returns the expiry in minutes. Enforces a resend cooldown."""
    s = get_settings()
    email = email.strip().lower()
    now = datetime.now(timezone.utc)
    last = (
        db.query(EmailOTP).filter(EmailOTP.email == email, EmailOTP.purpose == purpose)
        .order_by(EmailOTP.id.desc()).first()
    )
    if last:
        wait = s.otp_resend_seconds - (now - _aware(last.created_at)).total_seconds()
        if wait > 0:
            raise HTTPException(status_code=429, detail=f"Please wait {int(wait) + 1}s before requesting another code.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    # Email first: if sending fails nothing is stored and the person can retry straight away.
    send_otp_email(email, name, code, s.otp_expiry_minutes, purpose)
    db.query(EmailOTP).filter(EmailOTP.email == email, EmailOTP.purpose == purpose, EmailOTP.consumed == False).update({"consumed": True})  # noqa: E712
    db.add(EmailOTP(
        email=email, purpose=purpose, code_hash=_hash(email, purpose, code),
        expires_at=now + timedelta(minutes=s.otp_expiry_minutes),
    ))
    db.commit()
    return s.otp_expiry_minutes


def check_otp(db: Session, email: str, purpose: str, code: str) -> EmailOTP:
    """Validate the code (does not consume it; caller marks consumed once registration is saved)."""
    s = get_settings()
    email = email.strip().lower()
    code = (code or "").strip()
    row = (
        db.query(EmailOTP).filter(EmailOTP.email == email, EmailOTP.purpose == purpose, EmailOTP.consumed == False)  # noqa: E712
        .order_by(EmailOTP.id.desc()).first()
    )
    if not row:
        raise HTTPException(status_code=400, detail="Please request an email verification code first.")
    if _aware(row.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="The code has expired. Request a new one.")
    if row.attempts >= s.otp_max_attempts:
        raise HTTPException(status_code=429, detail="Too many wrong attempts. Request a new code.")
    if not hmac.compare_digest(row.code_hash, _hash(email, purpose, code)):
        row.attempts += 1
        db.commit()
        left = max(s.otp_max_attempts - row.attempts, 0)
        raise HTTPException(status_code=400, detail=f"Incorrect code. {left} attempt(s) left.")
    return row
