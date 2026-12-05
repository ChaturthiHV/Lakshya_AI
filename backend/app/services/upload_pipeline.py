"""Shared upload pipeline for academic calendars and class timetables (student and admin).

file (pdf / docx / xlsx / csv / ics / photo) -> doc_reader -> exact table reading when possible,
vision model otherwise -> validation in code -> rows for the person to review. Nothing is saved here.
"""
from __future__ import annotations

import csv
import io
from typing import Any

from .ai_service import extract_calendar_events_with_ai, extract_timetable_with_ai
from .doc_reader import DocContent, UnsupportedDocument, read_document
from .parsers import parse_calendar_csv_bytes, parse_ics_bytes
from .timetable_parse import normalize_slots, slots_from_grids

AI_OFF_NOTE = "AI reading is switched off for your profile, so photos, scans and free-form PDFs cannot be read. Turn AI on in Profile, or upload a CSV/Excel table."
NO_KEY_NOTE = "Could not read anything from this file. Try a straight-on, well-lit photo (or a cleaner PDF) and make sure the whole page is in the frame."


def _calendar_table_to_csv(doc: DocContent) -> bytes | None:
    """An Excel/CSV/Word table that already has title + date columns is read exactly, with no AI."""
    for g in doc.grids:
        if not g:
            continue
        head = [str(c).strip().lower() for c in g[0]]
        has_title = any(h in ("title", "event", "name", "description", "particulars") for h in head)
        has_date = any(h in ("start_date", "start", "date", "from") for h in head)
        if has_title and has_date:
            norm = ["title" if h in ("event", "name", "description", "particulars") else ("start_date" if h in ("start", "date", "from") else h) for h in head]
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(norm)
            for r in g[1:]:
                w.writerow(r + [""] * (len(norm) - len(r)))
            return buf.getvalue().encode("utf-8")
    return None


async def calendar_rows_from_upload(data: bytes, filename: str, ai_enabled: bool) -> tuple[list[dict[str, Any]], str, list[str]]:
    """Returns (raw/validated rows, text for window detection, notes). Raises UnsupportedDocument."""
    doc = read_document(data, filename)
    notes = list(doc.notes)
    if doc.kind == "ics":
        return parse_ics_bytes(data), "", notes
    if doc.kind in ("csv", "sheet", "docx"):
        csv_bytes = data if doc.kind == "csv" else _calendar_table_to_csv(doc)
        if csv_bytes:
            try:
                rows = parse_calendar_csv_bytes(csv_bytes)
                if rows:
                    return rows, doc.any_text, notes
            except Exception:
                pass
    text = doc.any_text
    if not ai_enabled:
        notes.append(AI_OFF_NOTE)
        return [], text, notes
    rows = await extract_calendar_events_with_ai(True, raw_text=text, images=doc.images)
    if not rows:
        notes.append(NO_KEY_NOTE)
    elif doc.kind in ("image", "pdf_scanned"):
        notes.append("Read from a photo/scan: please check every date against your original before saving.")
    return rows, text, notes


async def timetable_from_upload(data: bytes, filename: str, ai_enabled: bool) -> dict[str, Any]:
    """Returns {"slots": [...validated...], "method": table|grid|ai|none, "notes": [...]}. Raises UnsupportedDocument."""
    doc = read_document(data, filename)
    notes = list(doc.notes)
    raw, method = slots_from_grids(doc.grids)
    # a table read exactly is trusted when it found a real timetable; a stray 1-2 row table is not
    if len(raw) < 3:
        raw, method = [], ""
    if not raw:
        if doc.kind == "ics":
            raise UnsupportedDocument("A timetable cannot be read from an ICS file. Use an image, PDF, Word, Excel or CSV.")
        if not ai_enabled:
            notes.append(AI_OFF_NOTE)
            return {"slots": [], "method": "none", "notes": notes}
        raw = await extract_timetable_with_ai(True, raw_text=doc.any_text, images=doc.images)
        method = "ai"
        if not raw:
            notes.append(NO_KEY_NOTE)
            method = "none"
        elif doc.kind in ("image", "pdf_scanned"):
            notes.append("Read from a photo/scan: please check every day and time against your original before saving.")
    slots = normalize_slots(raw)
    if method == "ai" and slots:
        notes.append("Rows marked 'check' were hard to read. Fix or untick them.")
    return {"slots": slots, "method": method, "notes": notes}
