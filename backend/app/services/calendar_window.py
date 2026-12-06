"""Academic-calendar window: from the commencement of classes (the line marked with *) to the last working day.

A university calendar lists many things; only the class period matters for a student's timetable:
  commencement of classes (*)  ->  holidays, CIEs, submissions ...  ->  last working day
Rows before the commencement are dropped. Rows after the last working day (usually exams) are kept but flagged
so the review screen can leave them unticked.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Optional

from dateutil.parser import parse as parse_dt


COMMENCE_RE = re.compile(
    r"commencement|commence\b|(?:beginning|start|opening)\s+of\s+(?:the\s+)?(?:classes|semester|term|instruction)|"
    r"classes?\s+(?:begin|start|commence)|reopening",
    re.I,
)
LWD_RE = re.compile(
    r"last\s+working\s+day|last\s+day\s+of\s+(?:instruction|classes|working|teaching)|"
    r"end\s+of\s+(?:the\s+)?(?:classes|instruction|semester\s+classes)|closure\s+of\s+(?:the\s+)?semester",
    re.I,
)

_MONTHS = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_DATE_PATTERNS = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b"),
    re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTHS}[a-z]*\.?,?\s+\d{{2,4}}\b", re.I),
    re.compile(rf"\b{_MONTHS}[a-z]*\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}\b", re.I),
]


def dates_in_line(line: str) -> list[date]:
    found: list[tuple[int, date]] = []
    for pat in _DATE_PATTERNS:
        for m in pat.finditer(line):
            raw = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", m.group(0), flags=re.I)
            try:
                d = date.fromisoformat(raw) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw) else parse_dt(raw, dayfirst=True).date()
            except Exception:
                continue
            if 2020 <= d.year <= 2035:
                found.append((m.start(), d))
    found.sort(key=lambda x: x[0])
    return [d for _, d in found]


def find_window_in_text(text: str) -> tuple[Optional[str], Optional[str], bool]:
    """Scan raw calendar text. Returns (commencement, last_working_day, star_marked_commencement_found)."""
    commence: list[tuple[bool, date]] = []
    lwd: list[tuple[bool, date]] = []
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    for i, ln in enumerate(lines):
        # a date may sit on the line itself or on the next one (table rows get split across lines)
        ctx = ln if dates_in_line(ln) else (ln + " " + lines[i + 1] if i + 1 < len(lines) else ln)
        ds = dates_in_line(ctx)
        if not ds:
            continue
        starred = "*" in ln
        if COMMENCE_RE.search(ln):
            commence.append((starred, ds[0]))
        if LWD_RE.search(ln):
            lwd.append((starred, ds[-1]))
    star = [d for s, d in commence if s]
    c = min(star) if star else (min(d for _, d in commence) if commence else None)
    e = max(d for _, d in lwd) if lwd else None
    return (c.isoformat() if c else None, e.isoformat() if e else None, bool(star))


def window_from_rows(rows: list[dict[str, Any]]) -> tuple[Optional[str], Optional[str], bool]:
    """Find the window among already-extracted rows (AI or ICS/CSV)."""
    commence, lwd, star = [], [], False
    for r in rows:
        if not r.get("valid"):
            continue
        title = r.get("title", "")
        if COMMENCE_RE.search(title):
            commence.append((("*" in title) or bool(r.get("starred")), r["start_date"]))
        if LWD_RE.search(title):
            lwd.append(r.get("end_date") or r["start_date"])
    starred = [d for s, d in commence if s]
    star = bool(starred)
    c = min(starred) if starred else (min(d for _, d in commence) if commence else None)
    e = max(lwd) if lwd else None
    return c, e, star


def working_days(start_iso: str, end_iso: str, holidays: set[str]) -> int:
    d, end, n = date.fromisoformat(start_iso), date.fromisoformat(end_iso), 0
    while d <= end:
        if d.weekday() < 5 and d.isoformat() not in holidays:
            n += 1
        d += timedelta(days=1)
    return n


def finalize_calendar_rows(raw_rows: list[dict[str, Any]], raw_text: str = "") -> dict[str, Any]:
    """Validate rows and keep only the class period. Returns rows (+ in_window flag) and the detected window."""
    from .parsers import validate_calendar_row  # imported here so the scheduler can use this module without pandas/pdf libs

    rows = [validate_calendar_row(r) if "valid" not in r else r for r in raw_rows]
    # carry the star marker the AI saw into the row so it can be preferred
    for raw, row in zip(raw_rows, rows):
        row["starred"] = bool(raw.get("starred"))

    # HOLIDAY RULE: a * or a bold date means holiday (commencement / last working day rows keep their own type)
    for raw, row in zip(raw_rows, rows):
        title = str(row.get("title") or "")
        marked = bool(raw.get("holiday_marked")) or "*" in title or "[BOLD]" in title
        if marked and row.get("valid") and not COMMENCE_RE.search(title) and not LWD_RE.search(title):
            row["event_type"] = "holiday"
            row["holiday_marked"] = True
            row["title"] = re.sub(r"\s*\[BOLD\]|\s*\*+\s*$|^\*+\s*", "", title).strip() or title

    c, e, star = window_from_rows(rows)
    if not (c and e):
        tc, te, tstar = find_window_in_text(raw_text)
        c, e, star = c or tc, e or te, star or tstar

    note = ""
    if not c:
        note = "Could not find the commencement of classes. Showing every row; please check the dates."
    elif not e:
        note = "Found the commencement of classes but not the last working day."

    dropped_before = 0
    kept: list[dict[str, Any]] = []
    for r in rows:
        r["in_window"] = True
        if r["valid"] and c:
            if r["start_date"] < c and not COMMENCE_RE.search(r["title"]):
                dropped_before += 1
                continue
            if e and r["start_date"] > e and not LWD_RE.search(r["title"]):
                r["in_window"] = False  # e.g. exams after the last working day: shown, but unticked by default
        kept.append(r)

    def _boundary(title: str, iso: str) -> dict[str, Any]:
        row = validate_calendar_row({"title": title, "event_type": "semester start or end", "start_date": iso, "end_date": iso, "confidence": "high"})
        row["in_window"], row["starred"] = True, False
        return row

    have = " | ".join(r["title"] for r in kept)
    if c and not COMMENCE_RE.search(have):
        kept.append(_boundary("Commencement of classes", c))
    if e and not LWD_RE.search(have):
        kept.append(_boundary("Last working day", e))
    kept.sort(key=lambda r: (r["start_date"] or "9999", r["title"]))

    holidays = {r["start_date"] for r in kept if r["valid"] and r["event_type"] in ("holiday", "fest")}
    return {
        "rows": kept,
        "window": {
            "commencement": c,
            "last_working_day": e,
            "starred": star,
            "working_days": working_days(c, e, holidays) if c and e and c <= e else None,
            "holidays": len(holidays),
        },
        "dropped_before_commencement": dropped_before,
        "window_note": note,
    }


def class_period(calendar_events: list[dict[str, Any]]) -> tuple[Optional[str], Optional[str]]:
    """(commencement, last_working_day) from stored calendar events. The student's own calendar wins over the college's."""
    best: tuple[Optional[str], Optional[str]] = (None, None)
    for scope in ("student", "college"):
        c, e = None, None
        for ev in calendar_events:
            if ev.get("scope", "student") != scope:
                continue
            title = ev.get("title", "")
            if COMMENCE_RE.search(title):
                c = min(c, ev["start_date"]) if c else ev["start_date"]
            if LWD_RE.search(title):
                end = ev.get("end_date") or ev["start_date"]
                e = max(e, end) if e else end
        if c or e:
            best = (c, e)
            break
    return best
