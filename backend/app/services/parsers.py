"""File parsing, Google Drive & YouTube link validation, date validation, and ICS export."""
from __future__ import annotations

from datetime import date, datetime
import io
import re
from typing import Any, Optional

from dateutil.parser import parse as parse_dt
from icalendar import Calendar as ICalCalendar, Event as ICalEvent
import pandas as pd
import pdfplumber

from ..core.config import EVENT_TYPES

_DRIVE_PATTERNS = [
    re.compile(r"drive\.google\.com/file/d/([a-zA-Z0-9_-]+)"),
    re.compile(r"drive\.google\.com/open\?id=([a-zA-Z0-9_-]+)"),
    re.compile(r"drive\.google\.com/uc\?(?:.*&)?id=([a-zA-Z0-9_-]+)"),
    re.compile(r"docs\.google\.com/(?:document|presentation|spreadsheets)/d/([a-zA-Z0-9_-]+)"),
]

_YT_PATTERNS = [
    re.compile(r"(?:youtube\.com/watch\?(?:.*&)?v=|youtu\.be/|youtube\.com/embed/)([a-zA-Z0-9_-]{11})"),
]


def extract_drive_file_id(url_or_id: str) -> Optional[str]:
    """Accept only Google Drive links (or raw Drive file IDs) and extract the file ID."""
    val = url_or_id.strip()
    if not val:
        return None
    for pat in _DRIVE_PATTERNS:
        m = pat.search(val)
        if m:
            return m.group(1)
    if re.fullmatch(r"[a-zA-Z0-9_-]{15,60}", val):
        return val
    return None


def build_drive_urls(file_id: str) -> dict[str, str]:
    """Build viewer and direct download URLs from a Drive file ID (no raw link exposed)."""
    return {
        "preview_url": f"https://drive.google.com/file/d/{file_id}/preview",
        "download_url": f"https://drive.google.com/uc?export=download&id={file_id}",
    }


def extract_youtube_video_id(url: str) -> Optional[str]:
    val = url.strip()
    for pat in _YT_PATTERNS:
        m = pat.search(val)
        if m:
            return m.group(1)
    return None


def build_youtube_embed_url(video_id: str) -> str:
    return f"https://www.youtube-nocookie.com/embed/{video_id}"


def format_indian_date_written(iso_date: str) -> str:
    """Write out dates like '3 December' because 03/04 is ambiguous in India (PDF CL4)."""
    d = date.fromisoformat(iso_date)
    return d.strftime("%-d %B %Y") if hasattr(d, "strftime") else d.isoformat()


def format_date_written_safe(iso_date: str) -> str:
    d = date.fromisoformat(iso_date)
    return f"{d.day} {d.strftime('%B %Y')}"


def _parse_flexible_date(raw: str) -> date:
    s = raw.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return date.fromisoformat(s)
    return parse_dt(s, dayfirst=True).date()


def validate_calendar_row(
    row: dict[str, Any],
    semester_start: Optional[str] = None,
    semester_end: Optional[str] = None,
) -> dict[str, Any]:
    """Validate extracted calendar rows in code (PDF A6 step 3). Impossible rows are flagged, not saved."""
    errors: list[str] = []
    title = str(row.get("title") or "").strip()
    if not title:
        errors.append("Missing event title")

    etype = str(row.get("event_type") or "other").strip().lower()
    if etype not in EVENT_TYPES:
        etype = "other"

    start_raw = str(row.get("start_date") or "").strip()
    end_raw = str(row.get("end_date") or start_raw).strip()

    parsed_start: Optional[date] = None
    parsed_end: Optional[date] = None

    try:
        parsed_start = _parse_flexible_date(start_raw)
    except Exception:
        errors.append(f"Invalid start date: {start_raw}")

    try:
        parsed_end = _parse_flexible_date(end_raw) if end_raw else parsed_start
    except Exception:
        errors.append(f"Invalid end date: {end_raw}")

    if parsed_start and parsed_end:
        if parsed_end < parsed_start:
            errors.append("End date cannot be before start date")
        if parsed_start.year < 2020 or parsed_start.year > 2035:
            errors.append("Date outside sensible year range (2020-2035)")
        if semester_start and parsed_start < date.fromisoformat(semester_start):
            errors.append(f"Before semester start ({semester_start})")
        if semester_end and parsed_end > date.fromisoformat(semester_end):
            errors.append(f"After semester end ({semester_end})")

    confidence = str(row.get("confidence") or ("low" if errors else "high")).lower()
    if errors:
        confidence = "low"

    start_iso = parsed_start.isoformat() if parsed_start else ""
    end_iso = parsed_end.isoformat() if parsed_end else start_iso

    return {
        "title": title,
        "event_type": etype,
        "start_date": start_iso,
        "end_date": end_iso,
        "start_written": format_date_written_safe(start_iso) if start_iso else start_raw,
        "end_written": format_date_written_safe(end_iso) if end_iso else end_raw,
        "subject_code": row.get("subject_code") or None,
        "confidence": confidence,
        "valid": len(errors) == 0,
        "errors": errors,
    }


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """Read text PDFs using pdfplumber in memory (file is never saved permanently)."""
    texts: list[str] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for idx, page in enumerate(pdf.pages, start=1):
            txt = page.extract_text() or ""
            if txt.strip():
                texts.append(f"--- Page {idx} ---\n{txt.strip()}")
    return "\n\n".join(texts)


_PAGE_MARK = re.compile(r"^-{2,}\s*page\s*\d+\s*-{2,}$", re.I)
_PAGE_NO = re.compile(r"^(page\s*)?\d{1,3}(\s*(of|/)\s*\d{1,3})?$|^[-–—\s]*\d{1,3}[-–—\s]*$", re.I)
_HEADING = re.compile(r"^(module|unit|chapter|part)\s*[-–—:.]?\s*(\d{1,2}|[ivx]{1,4})\b.{0,70}$", re.I)
_BOILER = re.compile(
    r"(visvesvaraya|\bvtu\b|belagavi|belgaum|prepared by|compiled by|faculty|department of|dept\.? of|"
    r"institute of technology|engineering college|academic year|scheme|syllabus|copyright|©|all rights reserved|"
    r"course code|course outcomes?|textbooks?|reference books?|question bank|scan(ned)? (by|with)|camscanner|"
    r"for more (notes|details)|downloaded from|notes\s*(by|from)|\bunit[- ]?\d)", re.I)
_URL = re.compile(r"(https?://|www\.|\b[\w.-]+@[\w.-]+\.\w+|\b\w+\.(com|in|org|edu)\b)", re.I)


def clean_note_text(text: str) -> str:
    """Make raw PDF text usable for quizzes/flashcards.

    Drops page markers, page numbers, 'Module 1' style headings, repeating headers/footers,
    URLs and college/VTU boilerplate, then re-joins lines that the PDF hard-wrapped mid-sentence.
    """
    if not text:
        return ""
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.replace("\r", "").split("\n")]
    norm = lambda ln: re.sub(r"\d+", "#", ln.lower())
    freq: dict[str, int] = {}
    for ln in lines:
        if ln:
            freq[norm(ln)] = freq.get(norm(ln), 0) + 1

    kept: list[str] = []
    for ln in lines:
        if not ln:
            kept.append("")
            continue
        short = len(ln) < 90
        if _PAGE_MARK.match(ln) or _PAGE_NO.match(ln):
            continue
        if _HEADING.match(ln) and len(ln) < 80:
            continue
        if _URL.search(ln) and short:
            continue
        if short and _BOILER.search(ln):
            continue
        if short and freq.get(norm(ln), 0) >= 3:  # running header / footer repeated on many pages
            continue
        kept.append(ln)

    out: list[str] = []
    for ln in kept:
        if not ln:
            if out and out[-1] != "":
                out.append("")
            continue
        if out and out[-1] != "":
            prev = out[-1]
            # A line continues the previous one only if it looks like a mid-sentence wrap (not a short heading).
            wrapped = (
                not re.search(r"[.!?:;]$", prev)
                and not re.match(r"^([•\-*]|\d+[.)])\s", ln)
                and (ln[:1].islower() or len(prev) >= 60)
            )
            if wrapped:
                out[-1] = (prev[:-1] + ln) if prev.endswith("-") and ln[:1].islower() else f"{prev} {ln}"
                continue
        out.append(ln)
    return "\n".join(out).strip()


def parse_ics_bytes(ics_bytes: bytes) -> list[dict[str, Any]]:
    """Parse ICS calendar file in code without AI (PDF A6 step 2)."""
    cal = ICalCalendar.from_ical(ics_bytes)
    rows: list[dict[str, Any]] = []
    for comp in cal.walk():
        if comp.name == "VEVENT":
            summary = str(comp.get("summary") or "").strip()
            dtstart = comp.get("dtstart")
            dtend = comp.get("dtend")
            if not dtstart:
                continue
            s_val = dtstart.dt
            s_date = s_val.date() if isinstance(s_val, datetime) else s_val
            if dtend:
                e_val = dtend.dt
                e_date = e_val.date() if isinstance(e_val, datetime) else e_val
            else:
                e_date = s_date
            low = summary.lower()
            etype = "other"
            if "holiday" in low:
                etype = "holiday"
            elif "exam" in low:
                etype = "theory exam"
            elif "internal" in low or "ia" in low:
                etype = "internal test"
            elif "submit" in low or "assignment" in low or "record" in low:
                etype = "submission"
            rows.append(
                validate_calendar_row({
                    "title": summary,
                    "event_type": etype,
                    "start_date": s_date.isoformat(),
                    "end_date": e_date.isoformat(),
                    "confidence": "high",
                })
            )
    return rows


def parse_calendar_csv_bytes(csv_bytes: bytes) -> list[dict[str, Any]]:
    """Parse CSV calendar rows using pandas with no AI."""
    df = pd.read_csv(io.BytesIO(csv_bytes))
    df.columns = [str(c).strip().lower() for c in df.columns]
    rows: list[dict[str, Any]] = []
    for _, rec in df.iterrows():
        rows.append(
            validate_calendar_row({
                "title": rec.get("title") or rec.get("event") or "",
                "event_type": rec.get("type") or rec.get("event_type") or "other",
                "start_date": rec.get("start_date") or rec.get("start") or rec.get("date") or "",
                "end_date": rec.get("end_date") or rec.get("end") or rec.get("start_date") or rec.get("date") or "",
                "subject_code": rec.get("subject_code") if pd.notna(rec.get("subject_code")) else None,
                "confidence": "high",
            })
        )
    return rows


def parse_timetable_csv_bytes(csv_bytes: bytes) -> list[dict[str, Any]]:
    """Parse weekly class timetable CSV into normalized weekday slots."""
    day_map = {
        "mon": 0, "monday": 0, "0": 0,
        "tue": 1, "tuesday": 1, "1": 1,
        "wed": 2, "wednesday": 2, "2": 2,
        "thu": 3, "thursday": 3, "3": 3,
        "fri": 4, "friday": 4, "4": 4,
        "sat": 5, "saturday": 5, "5": 5,
        "sun": 6, "sunday": 6, "6": 6,
    }
    df = pd.read_csv(io.BytesIO(csv_bytes))
    df.columns = [str(c).strip().lower() for c in df.columns]
    slots: list[dict[str, Any]] = []
    for _, rec in df.iterrows():
        d_raw = str(rec.get("day") or rec.get("day_of_week") or "mon").strip().lower()
        slots.append({
            "day_of_week": day_map.get(d_raw, 0),
            "start_time": str(rec.get("start_time") or rec.get("start") or "09:00").strip(),
            "end_time": str(rec.get("end_time") or rec.get("end") or "10:00").strip(),
            "label": str(rec.get("label") or rec.get("subject") or "Class").strip(),
            "lab_batch": str(rec.get("lab_batch") or "").strip() or None,
        })
    return slots


def dry_run_subjects_csv(csv_bytes: bytes) -> dict[str, Any]:
    """Validate bulk subjects CSV before import (PDF AD15)."""
    df = pd.read_csv(io.BytesIO(csv_bytes))
    df.columns = [str(c).strip().lower() for c in df.columns]
    required = {"code", "name", "semester"}
    missing_cols = sorted(required - set(df.columns))
    if missing_cols:
        return {"valid_rows": [], "errors": [f"Missing required columns: {', '.join(missing_cols)}"]}

    valid_rows = []
    errors = []
    for idx, rec in df.iterrows():
        row_num = int(idx) + 2
        code = str(rec.get("code") or "").strip()
        name = str(rec.get("name") or "").strip()
        try:
            sem = int(rec.get("semester"))
            if not (1 <= sem <= 8):
                raise ValueError("Semester must be 1-8")
        except Exception as exc:
            errors.append(f"Row {row_num}: invalid semester ({exc})")
            continue
        if not code or not name:
            errors.append(f"Row {row_num}: missing code or name")
            continue
        valid_rows.append({
            "id": int(rec["id"]) if "id" in df.columns and pd.notna(rec.get("id")) else None,
            "code": code,
            "name": name,
            "semester": sem,
            "credits": int(rec["credits"]) if "credits" in df.columns and pd.notna(rec.get("credits")) else 4,
            "subject_type": str(rec.get("subject_type") or "Theory").strip(),
            "is_elective": str(rec.get("is_elective") or "false").strip().lower() in ("true", "1", "yes"),
        })
    return {"valid_rows": valid_rows, "errors": errors}


def build_ics_export(events: list[dict[str, Any]], tasks: list[dict[str, Any]]) -> bytes:
    """Export student calendar events & study tasks as an .ics file (PDF CL12)."""
    cal = ICalCalendar()
    cal.add("prodid", "-//Lakshya AI//Academic & Career Planner//EN")
    cal.add("version", "2.0")
    for ev in events:
        ie = ICalEvent()
        ie.add("summary", ev["title"])
        ie.add("dtstart", date.fromisoformat(ev["start_date"]))
        ie.add("dtend", date.fromisoformat(ev.get("end_date") or ev["start_date"]))
        ie.add("categories", [ev.get("event_type", "event")])
        cal.add_component(ie)
    for t in tasks:
        if t.get("scheduled_date"):
            ie = ICalEvent()
            ie.add("summary", f"[{t.get('kind', 'study').title()}] {t['title']}")
            ie.add("dtstart", date.fromisoformat(t["scheduled_date"]))
            ie.add("dtend", date.fromisoformat(t["scheduled_date"]))
            cal.add_component(ie)
    return cal.to_ical()
