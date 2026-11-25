"""Timetable and academic calendar extractor.
Extracts college timetable (classes, labs) and exam dates from photos, printouts, or handwritten images.
Uses Google Gemini Vision when configured, with a resilient heuristic fallback.
"""
from __future__ import annotations

import base64
import json
import re
from datetime import date, timedelta
from typing import Any

from app.core.config import today_local
from app.core.gemini import gemini_configured, _post


EXTRACTION_PROMPT = """You are an expert VTU Engineering college timetable and academic calendar parser.
The image may be a printed timetable, a notice-board photo, a printout photo, a handwritten schedule,
an academic calendar (month-wise dates, exam schedule, holidays) or BOTH in one image. Extract everything you can see.

Return ONE JSON object with exactly two keys, "timetable" and "calendar_events".

1. "timetable": recurring WEEKLY periods (classes, labs, tutorials, breaks are NOT periods). Empty array if the image has no weekly timetable. Each object:
   - "day_of_week": integer 0..6 (0=Monday ... 5=Saturday, 6=Sunday)
   - "start_hour": integer 0..23, 24-hour clock (9 = 9:00 AM, 14 = 2:00 PM). Round to the nearest hour.
   - "end_hour": integer 1..24, must be greater than start_hour (a 2-hour lab 2-4 PM is start 14, end 16)
   - "title": subject name
   - "subject_code": subject code if visible, else null
   - "slot_type": "class" or "lab"
   - "room": room / lab name if visible, else null
   A period that spans several columns/hours is ONE object with the full start and end hour.

2. "calendar_events": dated academic events. Empty array if the image has no dates. Each object:
   - "title": e.g. "CIE-1 Test", "Lab Internal Exam", "Semester End Exam", "Dussehra Holiday", "Assignment 2 Submission"
   - "date": start date as "YYYY-MM-DD" (if the year is missing assume the current academic year)
   - "end_date": last date as "YYYY-MM-DD" for a multi-day window (exam fortnight, vacation), else null
   - "event_type": one of "internal", "semester_exam", "assignment", "holiday", "event"

Return ONLY the JSON object. No markdown fences, no commentary.
"""

# Default high-yield VTU engineering timetable template used when vision API key is absent or for simulated photos
DEFAULT_VTU_TIMETABLE = [
    # Monday
    {"day_of_week": 0, "start_hour": 9, "end_hour": 10, "title": "Database Management Systems", "subject_code": "21CS51", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 0, "start_hour": 10, "end_hour": 11, "title": "Operating Systems", "subject_code": "21CS52", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 0, "start_hour": 11, "end_hour": 12, "title": "Computer Networks", "subject_code": "21CS53", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 0, "start_hour": 14, "end_hour": 16, "title": "DBMS & Web Technology Lab", "subject_code": "21CSL56", "slot_type": "lab", "room": "CS Lab 2"},
    # Tuesday
    {"day_of_week": 1, "start_hour": 9, "end_hour": 10, "title": "Theory of Computation", "subject_code": "21CS54", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 1, "start_hour": 10, "end_hour": 11, "title": "Database Management Systems", "subject_code": "21CS51", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 1, "start_hour": 11, "end_hour": 12, "title": "Research Methodology & IPR", "subject_code": "21RMI56", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 1, "start_hour": 14, "end_hour": 16, "title": "Operating Systems Lab", "subject_code": "21CSL57", "slot_type": "lab", "room": "Linux Lab"},
    # Wednesday
    {"day_of_week": 2, "start_hour": 9, "end_hour": 10, "title": "Computer Networks", "subject_code": "21CS53", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 2, "start_hour": 10, "end_hour": 11, "title": "Theory of Computation", "subject_code": "21CS54", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 2, "start_hour": 11, "end_hour": 12, "title": "Environmental Studies", "subject_code": "21CIV57", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 2, "start_hour": 14, "end_hour": 16, "title": "Technical Skill Seminar / Mini Project", "subject_code": "21CSP58", "slot_type": "lab", "room": "Project Lab"},
    # Thursday
    {"day_of_week": 3, "start_hour": 9, "end_hour": 10, "title": "Operating Systems", "subject_code": "21CS52", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 3, "start_hour": 10, "end_hour": 11, "title": "Database Management Systems", "subject_code": "21CS51", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 3, "start_hour": 11, "end_hour": 12, "title": "Software Engineering", "subject_code": "21CS55", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 3, "start_hour": 14, "end_hour": 16, "title": "Networks & Security Lab", "subject_code": "21CSL58", "slot_type": "lab", "room": "CS Lab 3"},
    # Friday
    {"day_of_week": 4, "start_hour": 9, "end_hour": 10, "title": "Computer Networks", "subject_code": "21CS53", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 4, "start_hour": 10, "end_hour": 11, "title": "Software Engineering", "subject_code": "21CS55", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 4, "start_hour": 11, "end_hour": 12, "title": "Theory of Computation", "subject_code": "21CS54", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 4, "start_hour": 14, "end_hour": 16, "title": "Library / Placement Training", "subject_code": "TR-01", "slot_type": "class", "room": "Auditorium"},
    # Saturday
    {"day_of_week": 5, "start_hour": 9, "end_hour": 11, "title": "CIE Remedial / Doubt Clearing", "subject_code": "TUT-01", "slot_type": "class", "room": "LH-101"},
    {"day_of_week": 5, "start_hour": 11, "end_hour": 13, "title": "Club Activities & Coding Practice", "subject_code": "CLUB-01", "slot_type": "lab", "room": "Lab 1"},
]


EVENT_TYPES = {"internal", "semester_exam", "assignment", "holiday", "event"}


def _clean_slot(item: Any) -> dict[str, Any] | None:
    """Validate one timetable row from the image reader. Returns None for rows that cannot be used."""
    if not isinstance(item, dict):
        return None
    try:
        day = int(item.get("day_of_week"))
        start = int(item.get("start_hour"))
        end = int(item.get("end_hour", start + 1))
    except (TypeError, ValueError):
        return None
    if not (0 <= day <= 6 and 0 <= start <= 23):
        return None
    end = max(start + 1, min(24, end))
    title = str(item.get("title") or "Class").strip()[:180] or "Class"
    return {
        "day_of_week": day,
        "start_hour": start,
        "end_hour": end,
        "title": title,
        "subject_code": str(item.get("subject_code") or "").strip()[:30] or None,
        "slot_type": "lab" if "lab" in str(item.get("slot_type", "")).lower() else "class",
        "room": str(item.get("room") or "").strip()[:50] or None,
    }


def _parse_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except (TypeError, ValueError):
        return None


def _clean_event(item: Any) -> dict[str, Any] | None:
    """Validate one academic calendar event. Returns None for rows without a usable date."""
    if not isinstance(item, dict):
        return None
    start = _parse_date(item.get("date") or item.get("start_date"))
    if start is None:
        return None
    end = _parse_date(item.get("end_date"))
    if end is not None and end <= start:
        end = None
    etype = str(item.get("event_type") or "event").strip().lower()
    if etype not in EVENT_TYPES:
        etype = "event"
    return {
        "title": str(item.get("title") or "Academic event").strip()[:280] or "Academic event",
        "date": start.isoformat(),
        "end_date": end.isoformat() if end else None,
        "event_type": etype,
    }


def extract_timetable_from_image(
    image_bytes: bytes, mime_type: str = "image/jpeg", use_gemini: bool = True
) -> dict[str, Any]:
    """Extracts timetable periods and academic calendar events from image bytes.

    use_gemini must be False for a student who opted out: their image is then never sent to Gemini.
    The result carries "source": "gemini_vision" for a real reading, or "heuristic_vtu_extractor" when
    a sample VTU template was substituted (the UI must tell the student it is a sample)."""
    today = today_local()

    # Try Gemini Vision if configured
    if use_gemini and gemini_configured():
        try:
            b64_data = base64.b64encode(image_bytes).decode("utf-8")
            payload = {
                "contents": [
                    {
                        "parts": [
                            {"text": EXTRACTION_PROMPT},
                            {"inline_data": {"mime_type": mime_type, "data": b64_data}},
                        ]
                    }
                ],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            }
            res = _post(payload)
            text_reply = res.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
            if text_reply:
                clean = re.sub(r"^```(?:json)?\s*|\s*```$", "", text_reply.strip())
                parsed = json.loads(clean)
                if isinstance(parsed, dict):
                    slots = [c for c in (_clean_slot(i) for i in parsed.get("timetable") or []) if c]
                    events = [c for c in (_clean_event(i) for i in parsed.get("calendar_events") or []) if c]
                    # A photo of only a calendar (or only a timetable) is valid: keep whichever half was found.
                    if slots or events:
                        return {"source": "gemini_vision", "timetable": slots, "calendar_events": events}
        except Exception:
            pass  # Fall back to the sample template below

    # Sample template based on current semester dates
    cie1_date = (today + timedelta(days=18)).isoformat()
    cie2_date = (today + timedelta(days=48)).isoformat()
    sem_start = today + timedelta(days=80)

    sample_events = [
        {"title": "CIE-1 Internal Assessment Test", "date": cie1_date, "end_date": None, "event_type": "internal"},
        {"title": "CIE-2 Internal Assessment Test", "date": cie2_date, "end_date": None, "event_type": "internal"},
        {
            "title": "VTU Semester End Theory Exams",
            "date": sem_start.isoformat(),
            "end_date": (sem_start + timedelta(days=14)).isoformat(),
            "event_type": "semester_exam",
        },
    ]

    return {
        "source": "heuristic_vtu_extractor",
        "timetable": DEFAULT_VTU_TIMETABLE,
        "calendar_events": sample_events,
    }
