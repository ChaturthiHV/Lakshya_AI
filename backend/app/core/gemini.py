"""The only place that talks to Google Gemini.

Rules from the plan:
- The model name comes from config (GEMINI_MODEL); it is never hard-coded.
- A student who opted out gets HTTP 403 with detail {"code": "gemini_opted_out", "message": ...}.
- Callers pass pseudonymous data only; this module never adds names, emails or USNs.
- Structured output: the model is asked for JSON and the reply is validated with Pydantic.
"""
from __future__ import annotations

import json
import re
from typing import TypeVar

import httpx
from fastapi import HTTPException, status
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.models.student.user import User

T = TypeVar("T", bound=BaseModel)
_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiUnavailable(Exception):
    """Not configured, rate limited, timed out or returned something unusable."""


def require_gemini(user: User) -> None:
    """Raise the 403 the frontend expects when the student opted out (or never opted in)."""
    if not user.gemini_allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "gemini_opted_out",
                "message": "You have turned off Gemini assistance. You can turn it on again in your profile.",
            },
        )


def gemini_configured() -> bool:
    return bool(settings.gemini_api_key and settings.gemini_model)


def _post(payload: dict) -> dict:
    if not gemini_configured():
        raise GeminiUnavailable("Gemini is not configured on the server (GEMINI_API_KEY and GEMINI_MODEL).")
    url = _ENDPOINT.format(model=settings.gemini_model)
    try:
        res = httpx.post(
            url,
            json=payload,
            headers={"x-goog-api-key": settings.gemini_api_key},
            timeout=settings.gemini_timeout_seconds,
        )
    except httpx.HTTPError as e:
        raise GeminiUnavailable("Could not reach Gemini.") from e
    if res.status_code == 429:
        raise GeminiUnavailable("Gemini's free-tier rate limit was reached. Try again in a minute.")
    if res.status_code >= 400:
        raise GeminiUnavailable(f"Gemini returned an error ({res.status_code}).")
    return res.json()


def _text_of(data: dict) -> str:
    try:
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts).strip()
    except (KeyError, IndexError, TypeError) as e:
        raise GeminiUnavailable("Gemini returned an empty answer.") from e


def generate_text(system: str, contents: list[dict]) -> str:
    """contents: [{"role": "user"|"model", "text": "..."}]"""
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": c["role"], "parts": [{"text": c["text"]}]} for c in contents],
        "generationConfig": {"temperature": 0.4},
    }
    return _text_of(_post(payload))


def generate_structured(system: str, prompt: str, model_cls: type[T]) -> T:
    """Ask for JSON that matches model_cls and validate it. Raises GeminiUnavailable if it does not."""
    schema = json.dumps(model_cls.model_json_schema())
    payload = {
        "systemInstruction": {"parts": [{"text": f"{system}\nAnswer with JSON only that matches this JSON schema: {schema}"}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }
    text = _text_of(_post(payload))
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        return model_cls.model_validate_json(text)
    except ValidationError as e:
        raise GeminiUnavailable("Gemini's answer did not match the expected format.") from e


def unavailable_http(e: GeminiUnavailable) -> HTTPException:
    return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))
