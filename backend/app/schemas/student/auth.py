import re
import uuid

from pydantic import BaseModel, EmailStr, Field, field_validator

# VTU university seat number, for example 1VI21CS001 or 4SF22AI045.
USN_PATTERN = re.compile(r"^[1-9][A-Z]{2}\d{2}[A-Z]{2,3}\d{3}$")


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    usn: str | None = None  # optional: the sign-up form no longer asks for it
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Enter your full name.")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("usn")
    @classmethod
    def _usn(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip().upper()
        if not USN_PATTERN.match(v):
            raise ValueError("Enter a valid VTU USN, for example 1VI21CS001.")
        return v


class RegisterOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    role: str


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class MeOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    role: str
    consent_answered: bool


class ConsentOut(BaseModel):
    text: str


class ConsentIn(BaseModel):
    gemini_allowed: bool
