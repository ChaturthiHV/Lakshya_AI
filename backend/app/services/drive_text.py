"""Fetch the text of a public Google Drive PDF so quizzes/flashcards can use the real notes.

Until now text only existed when an admin uploaded a PDF by hand (2 of 537 imported notes had any).
This pulls it on first use, cleans it, and the caller stores it on the NoteResource row.
Best effort: never raises; returns "" when the file is private, not a PDF, too big or Drive is unreachable.
"""
from __future__ import annotations

import io
import logging
import time

import httpx
import pdfplumber

from .parsers import clean_note_text

log = logging.getLogger(__name__)
MAX_BYTES = 15 * 1024 * 1024
MAX_PAGES = 60
_FAILED: dict[str, float] = {}  # file_id -> time of last failure, so a private file is not retried on every click
RETRY_AFTER_S = 3600


def _pdf_to_text(data: bytes) -> str:
    parts: list[str] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages[:MAX_PAGES]:
            parts.append(page.extract_text() or "")
    return "\n".join(parts)


def fetch_drive_pdf_text(file_id: str, timeout: float = 12.0) -> str:
    if not file_id:
        return ""
    if time.time() - _FAILED.get(file_id, 0) < RETRY_AFTER_S:
        return ""
    try:
        with httpx.Client(follow_redirects=True, timeout=timeout) as c:
            r = c.get("https://drive.google.com/uc", params={"export": "download", "id": file_id})
            if not r.content.startswith(b"%PDF"):
                # Large files return an HTML "can't scan for viruses" page; retry with the confirm flag.
                r = c.get("https://drive.google.com/uc", params={"export": "download", "id": file_id, "confirm": "t"})
            data = r.content
        if not data.startswith(b"%PDF") or len(data) > MAX_BYTES:
            raise ValueError("not a public PDF within the size limit")
        text = clean_note_text(_pdf_to_text(data))
        if len(text) < 200:  # scanned/image PDF: nothing usable
            raise ValueError("no selectable text")
        return text[:40000]
    except Exception as ex:  # noqa: BLE001
        _FAILED[file_id] = time.time()
        log.info("drive_text: %s unavailable (%s)", file_id, ex)
        return ""


def fetch_google_file_text(file_id: str, link_type: str, timeout: float = 12.0) -> str:
    """Plain text of a public Google Doc or Slides file (exported as text). Best effort, never raises."""
    base = {"gdoc": "https://docs.google.com/document/d/{}/export", "gslides": "https://docs.google.com/presentation/d/{}/export"}.get(link_type)
    if not file_id or not base:
        return ""
    key = f"{link_type}:{file_id}"
    if time.time() - _FAILED.get(key, 0) < RETRY_AFTER_S:
        return ""
    try:
        with httpx.Client(follow_redirects=True, timeout=timeout) as c:
            r = c.get(base.format(file_id), params={"format": "txt"})
        text = clean_note_text(r.text) if r.status_code == 200 and "text/plain" in r.headers.get("content-type", "") else ""
        if len(text) < 80:
            raise ValueError("not public or empty")
        return text[:40000]
    except Exception as ex:  # noqa: BLE001
        _FAILED[key] = time.time()
        log.info("drive_text: %s unavailable (%s)", key, ex)
        return ""
