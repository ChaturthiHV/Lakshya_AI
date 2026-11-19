import hashlib, os, secrets, time
import jwt
from fastapi import Header, HTTPException

# Set JWT_SECRET (or SUPABASE_JWT_SECRET) in production. The default is only for local use.
SECRET = os.getenv("SUPABASE_JWT_SECRET") or os.getenv("JWT_SECRET") or "local-dev-secret-change-me-before-deploying"

def hash_pw(pw: str, salt: str | None = None):
    salt = salt or secrets.token_hex(16)
    return salt, hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()

def make_token(uid: str) -> str:
    return jwt.encode({"sub": uid, "aud": "authenticated", "exp": int(time.time()) + 7 * 86400}, SECRET, algorithm="HS256")

def current_user(authorization: str = Header(None)) -> str:
    try:
        return jwt.decode((authorization or "").removeprefix("Bearer "), SECRET, algorithms=["HS256"], audience="authenticated")["sub"]
    except Exception:
        raise HTTPException(401, "Your session expired. Log in again.")

def make_verify_token(uid: str) -> str:
    return jwt.encode({"sub": uid, "aud": "verify", "exp": int(time.time()) + 86400}, SECRET, algorithm="HS256")

def read_verify_token(t: str) -> str:
    try: return jwt.decode(t, SECRET, algorithms=["HS256"], audience="verify")["sub"]
    except Exception: raise HTTPException(400, "This link is invalid or has expired. Request a new one.")
