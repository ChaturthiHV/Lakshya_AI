"""Understand what a student says or types about their day ("I'm busy tomorrow 2 to 6", "holiday on Friday",
"DBMS class got extended till 5") and turn it into structured schedule changes.

AI (Gemini) is tried first, so Hindi / Kannada / Tamil ... and loose sentences work. If the AI is unreachable a
rule-based parser still handles the common English phrasings, so the feature never goes dead.
Pure Python apart from the AI call: no database access here.
"""
from __future__ import annotations

import difflib
import json
import re
from datetime import date, timedelta
from typing import Any, Optional

CHANGE_TYPES = ("busy", "holiday", "class_cancelled", "class_extended", "extra_class", "unwell")

_WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}
_TIME = r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?"


def hhmm_to_min(v: str) -> int:
    h, m = v.split(":")
    return int(h) * 60 + int(m)


def min_to_hhmm(m: int) -> str:
    m = max(0, min(m, 23 * 60 + 59))
    return f"{m // 60:02d}:{m % 60:02d}"


def _to_24h(h: int, mnt: int, mer: Optional[str], assume_pm_if_small: bool = True) -> int:
    mer = (mer or "").replace(".", "").lower()
    if mer == "pm" and h < 12:
        h += 12
    elif mer == "am" and h == 12:
        h = 0
    elif not mer and assume_pm_if_small and 1 <= h <= 7:
        h += 12  # "2 to 6" means the afternoon for a student's day
    return h * 60 + mnt


def parse_times(sentence: str) -> tuple[Optional[str], Optional[str]]:
    """Return (start, end) as HH:MM from phrases like '2 to 6', '10am-1pm', 'till 5:30', 'after 4'."""
    s = sentence.lower()
    m = re.search(rf"{_TIME}\s*(?:to|-|–|until|till|upto|up to)\s*{_TIME}", s)
    if m:
        h1, m1, mer1, h2, m2, mer2 = int(m.group(1)), int(m.group(2) or 0), m.group(3), int(m.group(4)), int(m.group(5) or 0), m.group(6)
        if mer2 and not mer1:
            mer1 = mer2 if h1 <= h2 or h2 == 12 else ("am" if mer2 == "pm" else "pm")
        a, b = _to_24h(h1, m1, mer1), _to_24h(h2, m2, mer2)
        if b <= a and not (a >= 18 * 60 and 0 < b < 240):
            b = a + 60
        return min_to_hhmm(a), min_to_hhmm(b)
    m = re.search(rf"(?:till|until|upto|up to|ends? at|ending at|extended to)\s*{_TIME}", s)
    if m:
        return None, min_to_hhmm(_to_24h(int(m.group(1)), int(m.group(2) or 0), m.group(3)))
    m = re.search(rf"(?:after|from|starting at|starts at)\s*{_TIME}", s)
    if m:
        return min_to_hhmm(_to_24h(int(m.group(1)), int(m.group(2) or 0), m.group(3))), None
    m = re.search(rf"\bat\s*{_TIME}", s)
    if m and (m.group(3) or m.group(2)):
        a = _to_24h(int(m.group(1)), int(m.group(2) or 0), m.group(3))
        return min_to_hhmm(a), None
    return None, None


def parse_dates(sentence: str, today: date) -> tuple[date, date]:
    """Resolve 'today', 'tomorrow', 'monday', 'from monday to wednesday', ISO or dd/mm dates."""
    s = sentence.lower()
    from .calendar_window import dates_in_line

    explicit = dates_in_line(sentence)
    if explicit:
        return explicit[0], explicit[-1] if len(explicit) > 1 else explicit[0]

    if "day after tomorrow" in s:
        d = today + timedelta(days=2)
        return d, d
    if "tomorrow" in s or "tmrw" in s:
        d = today + timedelta(days=1)
        return d, d
    if "next week" in s and not any(w in s for w in _WEEKDAYS):
        start = today + timedelta(days=(7 - today.weekday()))
        return start, start + timedelta(days=4)
    if "this week" in s and "end" not in s and not any(w in s for w in _WEEKDAYS):
        return today, today + timedelta(days=max(0, 4 - today.weekday()))

    found: list[date] = []
    for m in re.finditer(r"\b(" + "|".join(sorted(_WEEKDAYS, key=len, reverse=True)) + r")\b", s):
        wd = _WEEKDAYS[m.group(1)]
        delta = (wd - today.weekday()) % 7
        if delta == 0 and re.search(r"\bnext\s+" + m.group(1), s):
            delta = 7
        found.append(today + timedelta(days=delta))
    if found:
        if len(found) > 1 and re.search(r"\b(to|till|until|through|thru|-)\b", s):
            return min(found), max(found)
        return found[0], found[0]
    return today, today


def classify(sentence: str) -> str:
    s = sentence.lower()
    if re.search(r"\b(unwell|sick|fever|ill|not well|not feeling well|headache|low energy|tired|exhausted|rest day)\b", s):
        return "unwell"
    if re.search(r"\b(extended|extend|stretched|running late|ran late|ran over|went long|went on|continued|held back|overran|over ran)\b", s) and re.search(r"\b(class|classes|lecture|lab|session|period)\b", s):
        return "class_extended"
    if re.search(r"\b(extra|special|additional|makeup|make-up|remedial)\s+(class|lecture|lab|session)\b", s):
        return "extra_class"
    if re.search(r"\b(class|classes|lecture|lab)\b.*\b(cancel|cancelled|canceled|off|not there|no class)\b|\bno classes?\b|\bcancel", s):
        return "class_cancelled"
    if re.search(r"\b(holiday|holidays|leave|day off|off day|vacation|festival|bandh)\b", s):
        return "holiday"
    return "busy"


def _title_for(kind: str, sentence: str) -> str:
    cleaned = re.sub(r"\s+", " ", sentence).strip().strip(".")
    base = {
        "busy": "Busy", "holiday": "Holiday", "class_cancelled": "Classes cancelled",
        "class_extended": "Class extended", "extra_class": "Extra class", "unwell": "Unwell / low energy",
    }[kind]
    noun = re.search(r"\b(wedding|function|marriage|trip|travel|hackathon|interview|appointment|meeting|festival|puja|exam|test|lab|doctor|hospital|family|birthday|funeral|workshop|seminar|work)\b", cleaned, re.I)
    if noun and kind in ("busy", "holiday"):
        return f"{base}: {noun.group(1).lower()}"
    m = re.search(r"\b(?:for|because of|due to)\s+(.{3,40}?)(?:\s+(?:on|from|at|till|until|tomorrow|today)\b|$)", cleaned, re.I)
    return f"{base}: {m.group(1).strip()}" if m else base


def rules_parse(text: str, today: date) -> list[dict[str, Any]]:
    """Offline fallback: split into sentences and parse each into one change."""
    parts = [p.strip() for p in re.split(r"[.;\n]+|\band also\b|\balso\b|\bplus\b", text) if p.strip()]
    out = []
    for p in parts:
        kind = classify(p)
        d1, d2 = parse_dates(p, today)
        st, en = parse_times(p)
        out.append({
            "type": kind, "title": _title_for(kind, p), "start_date": d1.isoformat(), "end_date": d2.isoformat(),
            "start_time": st, "end_time": en, "reason": p[:200],
        })
    return out


async def ai_parse(text: str, today: date, class_ends: dict[int, str]) -> Optional[list[dict[str, Any]]]:
    from .ai_service import _call_gemini_rest, _strip_json_fences  # lazy: keeps this module light for tests

    names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    ends = ", ".join(f"{names[k]} last class ends {v}" for k, v in sorted(class_ends.items())) or "unknown"
    prompt = (
        f"Today is {today.isoformat()} ({names[today.weekday()]}) in India (IST). A college student told their planner the "
        "message below, in English or another Indian language (written or from speech, so it may be loose or have "
        "recognition mistakes). Work out EVERY schedule change it describes.\n"
        "Return ONLY JSON: {\"changes\": [{\"type\": \"busy|holiday|class_cancelled|class_extended|extra_class|unwell\", "
        "\"title\": \"short label\", \"start_date\": \"YYYY-MM-DD\", \"end_date\": \"YYYY-MM-DD\", "
        "\"start_time\": \"HH:MM or null\", \"end_time\": \"HH:MM or null\", \"reason\": \"what the student said, in English\"}]}\n"
        "Rules: busy = student cannot study/attend in that time (function, trip, appointment, work). holiday = whole day off, "
        "no classes. class_cancelled = classes not happening. class_extended = a class ran longer: start_time is when the "
        "normal class ended (null if unknown), end_time is the new end. extra_class = additional class. unwell = low energy. "
        "Resolve 'today', 'tomorrow', weekday names and ranges to real dates (never in the past). Use 24-hour HH:MM. "
        "Daytime hours like '2 to 6' mean 14:00-18:00. Leave a time null if the student did not say it. "
        f"Typical class end times: {ends}.\n"
        f"Student message: \"\"\"{text[:800]}\"\"\""
    )
    raw, _ = await _call_gemini_rest(prompt, json_mode=True, temperature=0.1)
    if not raw:
        return None
    try:
        parsed = json.loads(_strip_json_fences(raw))
    except Exception:
        return None
    changes = parsed.get("changes") if isinstance(parsed, dict) else None
    return changes if isinstance(changes, list) and changes else None


def normalize_changes(
    changes: list[dict[str, Any]],
    today: date,
    class_ends: dict[int, str],
) -> list[dict[str, Any]]:
    """Make every change safe and complete: valid type, dates in order, sensible default times."""
    out: list[dict[str, Any]] = []
    for c in changes[:8]:
        kind = c.get("type") if c.get("type") in CHANGE_TYPES else "busy"
        try:
            d1 = date.fromisoformat(str(c.get("start_date"))[:10])
        except Exception:
            d1 = today
        try:
            d2 = date.fromisoformat(str(c.get("end_date") or c.get("start_date"))[:10])
        except Exception:
            d2 = d1
        if d1 < today:
            d1 = today
        if d2 < d1:
            d2 = d1
        d2 = min(d2, d1 + timedelta(days=13))

        def _t(v: Any) -> Optional[str]:
            return v if isinstance(v, str) and re.fullmatch(r"\d{1,2}:\d{2}", v.strip()) else None

        st, en = _t(c.get("start_time")), _t(c.get("end_time"))
        st = min_to_hhmm(hhmm_to_min(st)) if st else None
        en = min_to_hhmm(hhmm_to_min(en)) if en else None

        if kind == "class_extended":
            st = st or class_ends.get(d1.weekday()) or "16:00"
            en = en or min_to_hhmm(hhmm_to_min(st) + 60)
        elif kind == "extra_class":
            st = st or "17:00"
            en = en or min_to_hhmm(hhmm_to_min(st) + 60)
        elif kind in ("busy", "unwell"):
            st = st or "09:00"
            en = en or ("20:00" if not c.get("start_time") else min_to_hhmm(hhmm_to_min(st) + 120))
        elif kind == "holiday":
            st, en = "00:00", "23:59"
        # class_cancelled: times optional (empty = every class that day)

        if st and en and hhmm_to_min(en) <= hhmm_to_min(st):
            en = min_to_hhmm(hhmm_to_min(st) + 60)

        out.append({
            "type": kind,
            "title": (str(c.get("title") or "").strip() or _title_for(kind, str(c.get("reason") or "")))[:120],
            "start_date": d1.isoformat(), "end_date": d2.isoformat(),
            "start_time": st, "end_time": en,
            "reason": str(c.get("reason") or "")[:200],
        })
    return out


async def interpret(text: str, today: date, class_ends: dict[int, str]) -> dict[str, Any]:
    source = "ai"
    raw = await ai_parse(text, today, class_ends)
    if not raw:
        source = "rules"
        raw = rules_parse(text, today)
    return {"changes": normalize_changes(raw, today, class_ends), "source": source}


# ---------------------------------------------------------------------------------------------------------------
# Task commands: "I finished DBMS", "need 30 more minutes for SQL", "move aptitude to tomorrow", "skip revision".
# Pure rules (no AI) so they always work. A sentence that is a task command is removed from the text before the
# schedule-change reader sees it, so "I finished DBMS" is never mistaken for "busy".
# ---------------------------------------------------------------------------------------------------------------
_STOP = {
    "the", "and", "for", "with", "that", "this", "task", "tasks", "study", "work", "homework", "need", "needs", "more",
    "extra", "time", "minutes", "minute", "mins", "min", "hour", "hours", "move", "push", "shift", "skip", "drop", "done",
    "finished", "completed", "complete", "tomorrow", "today", "postpone", "extend", "again", "have", "has", "just",
    "now", "can", "will", "want", "please", "about", "from", "into", "its", "was", "are", "not", "doing", "take", "taking",
    "another", "additional", "longer", "reschedule", "remove", "delete", "cancel", "over", "did",
}


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9+#]+", text.lower()) if len(w) >= 3 and w not in _STOP]


def _close(a: str, b: str) -> bool:
    return a == b or (len(a) >= 4 and len(b) >= 4 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.82)


def match_task(sentence: str, tasks: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """The task whose title shares the most words with the sentence (typo tolerant), or None."""
    sw = _words(sentence)
    best, best_score = None, 0
    for t in tasks:
        tw = _words(t["title"])
        score = sum(1 for w in sw if any(_close(w, x) for x in tw))
        if score > best_score:
            best, best_score = t, score
    return best


def _duration_minutes(s: str) -> Optional[int]:
    if re.search(r"\bhalf (an|a) hour\b", s):
        return 30
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:more|extra|additional)?\s*(hours?|hrs?|h|minutes?|mins?|m)\b", s)
    if m:
        n = float(m.group(1))
        return int(round(n * 60)) if m.group(2).startswith("h") else int(round(n))
    if re.search(r"\b(an?|one)\s+(?:extra\s+|more\s+|additional\s+)?hour\b", s):
        return 60
    return None


_SKIP_RE = r"\b(skip|drop|remove|delete|cancel|not doing|won'?t do|no need (to|for))\b"
_POST_RE = r"\b(postpone|postponed|push|move|shift|reschedule|defer)\b|\bdo\b.*\b(tomorrow|tmrw|later)\b"
_EXT_RE = r"\b(more|extra|extend|extension|longer|another|additional|add)\b"
_DONE_RE = r"\b(finished|completed|complete|done|solved|wrapped up|submitted|over with)\b"
_BARE_DONE = r"^\W*(i\s*(am|'m|have|'ve)?\s*)?(just\s*)?(done|finished|completed)(\s+(with\s+)?(this|it|the task|now))?\W*$"


def parse_task_command(
    sentence: str, tasks: list[dict[str, Any]], running: Optional[dict[str, Any]], today: date
) -> Optional[dict[str, Any]]:
    s = sentence.strip()
    low = s.lower()
    if len(low) < 3:
        return None
    task = match_task(s, tasks)

    def cmd(action: str, t: dict[str, Any], **extra: Any) -> dict[str, Any]:
        return {"action": action, "task_id": t["id"], "task_title": t["title"], "raw": s[:200], **extra}

    if re.search(_SKIP_RE, low) and task:
        return cmd("skip", task)
    if re.search(_POST_RE, low) and task:
        d1, _ = parse_dates(s, today)
        if d1 <= today:
            d1 = today + timedelta(days=1)
        return cmd("postpone", task, to_date=d1.isoformat())
    mins = _duration_minutes(low)
    if re.search(_EXT_RE, low) and (mins or "time" in low):
        t = task or running
        if t:
            return cmd("extend", t, minutes=max(5, min(240, mins or 15)))
    if task and re.search(_DONE_RE, low):
        return cmd("done", task)
    if running and re.search(_BARE_DONE, low):
        return cmd("done", running)
    return None


def split_task_commands(
    text: str, tasks: list[dict[str, Any]], running: Optional[dict[str, Any]], today: date
) -> tuple[list[dict[str, Any]], str]:
    """Pull task commands out of the text. Returns (commands, the remaining text for the schedule-change reader)."""
    parts = re.split(
        r"[.;\n]+|\band also\b|\balso\b|\bplus\b|\s+(?:and|then)\s+(?=(?:i\s+)?(?:finished|completed|done|need|postpone|push|move|skip|extend))",
        text,
    )
    commands: list[dict[str, Any]] = []
    rest: list[str] = []
    for p in (x.strip() for x in parts if x and x.strip()):
        c = parse_task_command(p, tasks, running, today)
        if c:
            commands.append(c)
        else:
            rest.append(p)
    return commands, ". ".join(rest)


# ---------------------------------------------------------------------------------------------------------------
# Adding ONE task by text or voice (English, Hindi, Kannada, Tamil, Telugu, Malayalam). Nothing is saved here: the
# student sees the result, can edit it, and only then does it become a task.
# ---------------------------------------------------------------------------------------------------------------

_NATIVE_DIGITS = {
    **{ord(c): str(i) for i, c in enumerate("०१२३४५६७८९")},   # Devanagari (Hindi)
    **{ord(c): str(i) for i, c in enumerate("೦೧೨೩೪೫೬೭೮೯")},   # Kannada
    **{ord(c): str(i) for i, c in enumerate("௦௧௨௩௪௫௬௭௮௯")},   # Tamil
    **{ord(c): str(i) for i, c in enumerate("౦౧౨౩౪౫౬౭౮౯")},   # Telugu
    **{ord(c): str(i) for i, c in enumerate("൦൧൨൩൪൫൬൭൮൯")},   # Malayalam
}
_TASK_KIND_WORDS = {
    "career": r"\b(interview|resume|aptitude|placement|coding round|leetcode|hackathon|internship)\b",
    "learning": r"\b(course|tutorial|learn|learning|youtube|skill|project)\b",
}


def _task_kind(text: str) -> str:
    s = text.lower()
    for kind, pat in _TASK_KIND_WORDS.items():
        if re.search(pat, s):
            return kind
    return "academic"


def _valid_hhmm(v: Any) -> Optional[str]:
    if isinstance(v, str) and re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", v.strip()):
        h, m = v.strip().split(":")
        return f"{int(h):02d}:{m}"
    if v == "24:00":
        return "24:00"
    return None


def rules_parse_task(text: str, today: date) -> dict[str, Any]:
    """Offline fallback. Understands English words and numerals in any script; other languages keep their words as the title."""
    clean = re.sub(r"\s+", " ", text.translate(_NATIVE_DIGITS)).strip()
    start, end = parse_times(clean)
    d, _ = parse_dates(clean, today)
    dur = _duration_minutes(clean.lower())
    title = clean
    for pat in (
        r"\b(?:from|at|after|till|until)?\s*\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s*(?:to|-|–|till|until)\s*\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b",
        r"\b(?:at|from)\s*\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b",
        r"\bfor\s+\d+(?:\.\d+)?\s*(?:hours?|hrs?|minutes?|mins?)\b",
        r"\b(?:day after tomorrow|tomorrow|tmrw|today|tonight)\b",
        r"^\s*(?:add|create|schedule|plan|put)\s+(?:a\s+)?(?:task\s+)?(?:to\s+)?",
    ):
        title = re.sub(pat, " ", title, flags=re.I)
    title = re.sub(r"\s+", " ", title).strip(" ,.-") or clean[:80]
    if start and not end:
        end = min_to_hhmm(min(1440, hhmm_to_min(start) + (dur or 60))) if hhmm_to_min(start) + (dur or 60) < 1440 else "24:00"
    return {
        "title": title[:220], "kind": _task_kind(clean), "date": d.isoformat(),
        "start_time": start, "end_time": end, "duration_minutes": dur or 60, "source": "rules",
    }


async def parse_new_task(text: str, today: date) -> dict[str, Any]:
    from .ai_service import _call_llm_rest, _strip_json_fences  # lazy: keeps this module light for tests

    names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    prompt = (
        f"Today is {today.isoformat()} ({names[today.weekday()]}) in India (IST). A college student wants to ADD ONE TASK to "
        "their day plan by typing or speaking. The message may be in English, Hindi, Kannada, Tamil, Telugu or Malayalam "
        "(native script or written in English letters), loose, or with speech-recognition mistakes.\n"
        "Return ONLY JSON: {\"title\": \"short task name, in the student's own words or English\", "
        "\"kind\": \"academic|career|learning\", \"date\": \"YYYY-MM-DD\", \"start_time\": \"HH:MM or null\", "
        "\"end_time\": \"HH:MM or null\", \"duration_minutes\": number or null}\n"
        "Rules: 24-hour HH:MM. Resolve today/tomorrow/weekday names (never in the past). Daytime hours like '2 to 6' mean 14:00-18:00. "
        "If the student gave only a start time and a length, compute end_time. Leave a time null if the student did not say it; "
        "never invent one. academic = college subjects, assignments, exams; career = placements, interviews, coding practice; "
        "learning = courses, self-study, projects. Do not add anything the student did not ask for.\n"
        f"Student message: \"\"\"{text[:400]}\"\"\""
    )
    try:
        raw, _ = await _call_llm_rest(prompt, json_mode=True, temperature=0.1, max_output_tokens=400)
        parsed = json.loads(_strip_json_fences(raw)) if raw else None
    except Exception:
        parsed = None
    base = rules_parse_task(text, today)
    if not isinstance(parsed, dict) or not str(parsed.get("title") or "").strip():
        return base
    try:
        d = date.fromisoformat(str(parsed.get("date")))
    except Exception:
        d = date.fromisoformat(base["date"])
    if d < today:
        d = today
    start, end = _valid_hhmm(parsed.get("start_time")), _valid_hhmm(parsed.get("end_time"))
    dur = parsed.get("duration_minutes")
    dur = int(dur) if isinstance(dur, (int, float)) and 5 <= dur <= 720 else (base["duration_minutes"] if not (start and end) else None)
    if start and end:
        sm, em = hhmm_to_min(start), hhmm_to_min(end)
        if 0 < em < 240 and sm >= 18 * 60:
            dur = (1440 - sm) + em
        elif em <= sm:
            end = None
        else:
            dur = em - sm
    kind = parsed.get("kind") if parsed.get("kind") in ("academic", "career", "learning") else base["kind"]
    return {"title": str(parsed["title"]).strip()[:220], "kind": kind, "date": d.isoformat(), "start_time": start, "end_time": end, "duration_minutes": dur or 60, "source": "ai"}
