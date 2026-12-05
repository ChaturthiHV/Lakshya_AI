"""Turn timetable tables / AI output into clean weekly slots, and check them in code.

Deterministic first (Excel, Word and PDF tables, CSV): a plain list (day,start,end,label) or a grid
(days x period times) is read exactly with no AI. Photos, handwriting and odd layouts go through the
vision model, then everything is normalised and validated here so a bad reading is flagged, not saved.
"""
from __future__ import annotations

import re
from typing import Any, Optional

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_DAY_MAP = {
    "mon": 0, "monday": 0, "tue": 1, "tues": 1, "tuesday": 1, "wed": 2, "wednesday": 2,
    "thu": 3, "thur": 3, "thurs": 3, "thursday": 3, "fri": 4, "friday": 4, "sat": 5, "saturday": 5, "sun": 6, "sunday": 6,
}
_BREAK_RE = re.compile(r"^\W*(tea|lunch|recess|break|short break|lunch break|interval|snacks?|free|nil|-+|—+|–+|x)\W*$", re.I)
_TIME_RE = re.compile(r"(\d{1,2})\s*[:.hH]?\s*(\d{2})?\s*([ap]\.?m\.?)?", re.I)
_RANGE_SPLIT = re.compile(r"\s*(?:-|–|—|to|till|until)\s*", re.I)
_BATCH_RE = re.compile(r"\b([A-Za-z]{1,2}\d)\s*[:\-–]\s*")


def parse_day(raw: Any) -> Optional[int]:
    s = str(raw if raw is not None else "").strip().lower().rstrip(".")
    if s in ("0", "1", "2", "3", "4", "5", "6"):
        return int(s)
    if s in _DAY_MAP:
        return _DAY_MAP[s]
    return _DAY_MAP.get(s[:3]) if len(s) >= 3 and s[:3] in _DAY_MAP and s.replace(" ", "").isalpha() and len(s) <= 10 else None


def parse_time(raw: Any, assume_pm_before: int = 8) -> Optional[str]:
    """'9', '9.30', '9:30 AM', '1.30pm', '0930', '09:00:00' -> 'HH:MM'. Bare hours 1..7 are afternoon (class hours)."""
    s = str(raw if raw is not None else "").strip()
    if not s:
        return None
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})(?:[:.]\d{2})?\s*([ap])?\.?m?\.?", s, re.I) or re.fullmatch(r"(\d{1,2})()\s*([ap])\.?m?\.?", s, re.I)
    if not m:
        m2 = re.fullmatch(r"(\d{2})(\d{2})", s)
        if m2:
            m = re.match(r"(\d{2})(\d{2})()", s)
        else:
            m3 = re.fullmatch(r"(\d{1,2})", s)
            if not m3:
                return None
            m = re.match(r"(\d{1,2})()()", s)
    h = int(m.group(1))
    mi = int(m.group(2) or 0)
    mer = (m.group(3) or "").lower()
    if mi > 59 or h > 24:
        return None
    if mer == "p" and h < 12:
        h += 12
    elif mer == "a" and h == 12:
        h = 0
    elif not mer and 1 <= h < assume_pm_before:
        h += 12
    if h == 24:
        h = 0
    return f"{h:02d}:{mi:02d}"


def parse_range(raw: Any) -> Optional[tuple[str, str]]:
    s = str(raw if raw is not None else "").strip()
    if not s or len(s) > 24:
        return None
    parts = _RANGE_SPLIT.split(s)
    if len(parts) != 2:
        return None
    a, b = parts[0].strip(), parts[1].strip()
    # "11:30-12:30 pm": the meridian at the end applies to both when the start has none
    mer = re.search(r"([ap])\.?m", b, re.I)
    a_t = parse_time(a if re.search(r"[ap]\.?m", a, re.I) or not mer else f"{a} {mer.group(1)}m")
    b_t = parse_time(b)
    if not a_t or not b_t:
        return None
    if b_t <= a_t:  # "11-12" (12 read as 12:00 is fine); "9-1" -> 13:00 handled by pm rule; otherwise try +12h on the end
        h, m = int(b_t[:2]), b_t[3:]
        if h < 12:
            b_t = f"{h + 12:02d}:{m}"
    return (a_t, b_t) if b_t > a_t else None


def _norm_label(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s if s is not None else "").replace("\n", " ")).strip(" /|-–")


def normalize_slot(raw: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    day = parse_day(raw.get("day") if raw.get("day") is not None else raw.get("day_of_week"))
    if day is None:
        errors.append(f"Unknown day: {raw.get('day', raw.get('day_of_week'))}")
    st = parse_time(raw.get("start_time") or raw.get("start"))
    en = parse_time(raw.get("end_time") or raw.get("end"))
    if not st:
        errors.append("Start time not understood")
    if not en:
        errors.append("End time not understood")
    if st and en and en <= st:
        errors.append("End time must be after start time")
    label = _norm_label(raw.get("label") or raw.get("subject"))
    if not label:
        errors.append("Missing class name")
    confidence = str(raw.get("confidence") or "high").lower()
    if st and (st < "05:00" or st > "21:30"):
        errors.append("Start time looks wrong (outside 05:00-21:30)")
    if st and en and not errors:
        dur = (int(en[:2]) * 60 + int(en[3:])) - (int(st[:2]) * 60 + int(st[3:]))
        if dur > 240:
            confidence = "low"  # a 4h+ block is probably two things read as one
    if errors:
        confidence = "low"
    return {
        "day_of_week": day if day is not None else 0,
        "day_label": DAY_NAMES[day] if day is not None else "?",
        "start_time": st or "",
        "end_time": en or "",
        "label": label,
        "lab_batch": (str(raw.get("lab_batch")).strip() or None) if raw.get("lab_batch") else None,
        "confidence": "low" if confidence == "low" else "high",
        "valid": not errors,
        "errors": errors,
    }


def normalize_slots(raw_slots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out, seen = [], set()
    for r in raw_slots:
        n = normalize_slot(r)
        key = (n["day_of_week"], n["start_time"], n["end_time"], n["label"].lower(), n["lab_batch"])
        if key in seen:
            continue
        seen.add(key)
        out.append(n)
    out.sort(key=lambda x: (x["day_of_week"], x["start_time"]))
    return out


# ------------------------------------------------------------ deterministic table readers

_ALIASES = {
    "day": {"day", "day_of_week", "weekday", "dow"},
    "start": {"start", "start_time", "from", "begin", "starts"},
    "end": {"end", "end_time", "to", "until", "ends"},
    "time": {"time", "timing", "timings", "period", "slot"},
    "label": {"label", "subject", "class", "course", "name", "title", "subject_name", "subject name"},
    "batch": {"lab_batch", "batch", "section", "group"},
}


def _header_map(row: list[str]) -> dict[str, int]:
    m: dict[str, int] = {}
    for i, c in enumerate(row):
        k = re.sub(r"[^a-z_ ]", "", str(c).strip().lower())
        k = k.strip().replace(" ", "_") if k.replace(" ", "_") in _ALIASES["day"] | _ALIASES["start"] | _ALIASES["end"] | _ALIASES["label"] | _ALIASES["batch"] | _ALIASES["time"] else k.strip()
        for name, al in _ALIASES.items():
            if k in al or k.replace("_", " ") in al:
                m.setdefault(name, i)
    return m


def _list_table(grid: list[list[str]]) -> Optional[list[dict[str, Any]]]:
    """Rows like day,start_time,end_time,label (or day,time '9:00-10:00',subject)."""
    for hi, row in enumerate(grid[:6]):
        h = _header_map(row)
        if "day" in h and "label" in h and (("start" in h and "end" in h) or "time" in h):
            slots = []
            for r in grid[hi + 1:]:
                get = lambda k: r[h[k]] if k in h and h[k] < len(r) else ""  # noqa: E731
                if not any(str(x).strip() for x in r):
                    continue
                if "start" in h and "end" in h:
                    st, en = get("start"), get("end")
                else:
                    rng = parse_range(get("time"))
                    st, en = (rng or ("", ""))
                slots.append({"day": get("day"), "start_time": st, "end_time": en, "label": get("label"), "lab_batch": get("batch") or None})
            return slots
    return None


def _split_batches(cell: str) -> list[tuple[Optional[str], str]]:
    ms = list(_BATCH_RE.finditer(cell))
    if len(ms) < 2:
        return [(None, cell)]
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(cell)
        out.append((m.group(1).upper(), _norm_label(cell[m.end():end])))
    return out


def _grid_oriented(g: list[list[str]]) -> Optional[list[dict[str, Any]]]:
    hi, cols = None, {}
    for i, row in enumerate(g):
        found = {ci: parse_range(c) for ci, c in enumerate(row)}
        found = {ci: r for ci, r in found.items() if r}
        if len(found) >= 3:
            hi, cols = i, found
            break
    if hi is None:
        return None
    order = sorted(cols)
    slots: list[dict[str, Any]] = []
    for row in g[hi + 1:]:
        day = None
        for c in row[: order[0]]:
            day = parse_day(str(c).strip())
            if day is not None:
                break
        if day is None:
            continue
        i = 0
        while i < len(order):
            ci = order[i]
            cell = _norm_label(row[ci] if ci < len(row) else "")
            if not cell or _BREAK_RE.match(cell):
                i += 1
                continue
            j = i
            while j + 1 < len(order) and order[j + 1] == order[j] + 1 and _norm_label(row[order[j + 1]] if order[j + 1] < len(row) else "").lower() == cell.lower():
                j += 1  # one merged cell (lab block) reads the same across the columns it covers
            for batch, lbl in _split_batches(cell):
                if lbl and not _BREAK_RE.match(lbl):
                    slots.append({"day": DAY_NAMES[day], "start_time": cols[order[i]][0], "end_time": cols[order[j]][1], "label": lbl, "lab_batch": batch})
            i = j + 1
    return slots or None


def slots_from_grids(grids: list[list[list[str]]]) -> tuple[list[dict[str, Any]], str]:
    """Best deterministic reading of any table in the document. Returns (raw slots, method) or ([], '')."""
    best: tuple[list[dict[str, Any]], str] = ([], "")
    for g in grids:
        if not g:
            continue
        cands = [(_list_table(g), "table")]
        width = max(len(r) for r in g)
        padded = [r + [""] * (width - len(r)) for r in g]
        cands.append((_grid_oriented(padded), "grid"))
        cands.append((_grid_oriented([list(c) for c in zip(*padded)]), "grid"))  # days across the top, times down the side
        for slots, how in cands:
            if slots and len(slots) > len(best[0]):
                best = (slots, how)
    return best
