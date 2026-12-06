"""Load module names/descriptions and YouTube search links (data/modules_yt/*.csv) into the app.

Built from the VTU workbook by scripts/build_modules_yt_csv.py. Idempotent; runs on startup after notes_loader.
Rules
- Subject: exact code match first; else same branch+semester with the same 3-digit number and a similar name
  (e.g. BAI501 vs BCS501); else created. A subject whose code matches but whose name differs a lot is reported, not touched.
- Modules: placeholder modules ("Module 3", "Lab programs") get the real title/description; real titles are never overwritten.
- YouTube: the workbook only has youtube.com/results?search_query=... links (no video IDs), so they are stored as
  SubjectResource(kind="youtube_search", link_type="ytsearch") and open in YouTube. They cannot be embedded.
"""
from __future__ import annotations

import csv
import hashlib
import logging
import re
from pathlib import Path
from urllib.parse import urlparse

from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from ..models import Module, Subject, SubjectResource
from .subject_policy import default_priority, is_excluded, is_module_free

log = logging.getLogger(__name__)
DIR = Path(__file__).resolve().parents[3] / "data" / "modules_yt"
PLACEHOLDER = re.compile(r"^(Module \d+|Lab programs)$")


def _read(name: str) -> list[dict]:
    p = DIR / name
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _num(code: str) -> str | None:
    m = re.search(r"(\d{3})", code)
    return m.group(1) if m else None


def _int(v: str | None) -> int | None:
    try:
        return int(float(v)) if v not in (None, "") else None
    except ValueError:
        return None


def _subject_type(code: str, name: str) -> str:
    return "Lab" if "lab" in name.lower() or re.match(r"^[A-Z]+L\d{3}", code.upper()) else "Theory"


def _find_or_create(db: Session, scheme_id: int, br, sem: int, code: str, name: str, credits: int | None, stats: dict):
    sub = db.query(Subject).filter(Subject.scheme_id == scheme_id, Subject.branch_id == br.id, Subject.semester == sem,
                                   Subject.code == code, Subject.is_deleted == False).first()
    if sub:
        if name and fuzz.token_set_ratio(sub.name.lower(), name.lower()) < 40:
            stats["conflicts"].append(f"{br.code} sem{sem} {code}: app '{sub.name}' vs sheet '{name}'")
            return None
        return sub
    n = _num(code)
    if n:
        for cand in db.query(Subject).filter(Subject.scheme_id == scheme_id, Subject.branch_id == br.id,
                                             Subject.semester == sem, Subject.is_deleted == False).all():
            if _num(cand.code) == n and fuzz.token_set_ratio(cand.name.lower(), name.lower()) >= 40:
                stats["aliases"].append(f"{br.code} sem{sem}: sheet {code} treated as app {cand.code} ({cand.name})")
                return cand
    st = _subject_type(code, name)
    sub = Subject(scheme_id=scheme_id, branch_id=br.id, semester=sem, code=code, name=name or code,
                  credits=credits or (1 if st == "Lab" else 3), description="", subject_type=st, is_elective=False,
                  priority=default_priority(code, name or code, st, credits))
    db.add(sub)
    db.flush()
    stats["subjects"] += 1
    return sub


def _read_draft() -> dict[str, dict[int, tuple[str, str]]]:
    """modules_draft.psv (pipe separated): codes|module_no|module_title|description. One row may serve several codes."""
    p = DIR / "modules_draft.psv"
    out: dict[str, dict[int, tuple[str, str]]] = {}
    if not p.exists():
        return out
    with p.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="|"):
            n = _int(r.get("module_no"))
            if n is None:
                continue
            for code in (r.get("codes") or "").split(";"):
                if code.strip():
                    out.setdefault(code.strip(), {})[n] = ((r.get("module_title") or "").strip(), (r.get("description") or "").strip())
    return out


def fill_missing_modules(db: Session, stats: dict | None = None) -> dict:
    """Give EVERY chapter a real name and description.

    1. A subject whose chapters are still 'Module 3' style placeholders copies them from another branch's
       subject with the same code (the workbook lists a code under one branch only, e.g. BCS503).
    2. Anything still left uses data/modules_yt/modules_draft.psv (drafted from the standard VTU 2022 topic
       lists; staff should proof-read). Real titles and real descriptions are never overwritten.
    """
    stats = stats if stats is not None else {}
    stats.setdefault("modules_copied", 0)
    stats.setdefault("modules_drafted", 0)
    subjects = db.query(Subject).filter(Subject.is_deleted == False).all()  # noqa: E712
    mods_by_sub: dict[int, list[Module]] = {}
    for m in db.query(Module).filter(Module.is_deleted == False).all():  # noqa: E712
        mods_by_sub.setdefault(m.subject_id, []).append(m)

    def needs(m: Module) -> bool:
        return bool(PLACEHOLDER.match(m.title or "")) or not (m.description or "").strip()

    # 1. same code, other branch
    donors: dict[str, dict[int, Module]] = {}
    for sub in subjects:
        real = {m.module_number: m for m in mods_by_sub.get(sub.id, []) if not PLACEHOLDER.match(m.title or "") and (m.description or "").strip()}
        if real and len(real) >= len(donors.get(sub.code, {})):
            donors[sub.code] = real
    for sub in subjects:
        for m in mods_by_sub.get(sub.id, []):
            d = donors.get(sub.code, {}).get(m.module_number)
            if d is not None and d.subject_id != sub.id and needs(m):
                if PLACEHOLDER.match(m.title or ""):
                    m.title = d.title
                if not (m.description or "").strip():
                    m.description = d.description
                if not m.topics and d.topics:
                    m.topics = list(d.topics)
                stats["modules_copied"] += 1

    # 2. drafted list for whatever is left
    draft = _read_draft()
    for sub in subjects:
        spec = draft.get(sub.code)
        if not spec:
            continue
        for m in mods_by_sub.get(sub.id, []):
            row = spec.get(m.module_number)
            if row and needs(m):
                title, desc = row
                if PLACEHOLDER.match(m.title or ""):
                    m.title = title
                if not (m.description or "").strip():
                    m.description = desc
                stats["modules_drafted"] += 1
    db.commit()
    return stats


def load_modules_yt(db: Session) -> dict:
    from seed import ensure_roster_branches

    stats = {"subjects": 0, "modules_updated": 0, "modules_created": 0, "youtube": 0, "conflicts": [], "aliases": []}
    mrows, yrows = _read("modules.csv"), _read("youtube_links.csv")
    if not (mrows or yrows):
        return fill_missing_modules(db, stats)
    branches = ensure_roster_branches(db)
    if not branches:
        return stats
    scheme_id = next(iter(branches.values())).scheme_id
    subs: dict[tuple, Subject | None] = {}

    def get_sub(branch, sem, code, name="", credits=None):
        key = (branch, sem, code)
        if key not in subs:
            br = branches.get(branch)
            if is_excluded(branch, sem, code):
                subs[key] = None  # subject this branch does not offer
                return None
            subs[key] = _find_or_create(db, scheme_id, br, sem, code, name, credits, stats) if br else None
        return subs[key]

    for r in mrows:
        sem = _int(r["semester"])
        sub = get_sub(r["branch"], sem, r["subject_code"], r["subject_name"], _int(r["credits"]))
        if not sub:
            continue
        mno = _int(r["module_no"])
        desc = (r["description"] or "").strip()
        if mno is not None and is_module_free(sub.subject_type, sub.name):
            continue  # no chapters for labs, projects, internships and NSS/Yoga
        if mno is None:  # subject-level row
            if desc and not sub.description:
                sub.description = desc
            continue
        mod = db.query(Module).filter(Module.subject_id == sub.id, Module.module_number == mno, Module.is_deleted == False).first()
        if mod is None:
            db.add(Module(subject_id=sub.id, module_number=mno, title=r["module_title"], description=desc, topics=[], estimated_hours=4.0))
            stats["modules_created"] += 1
        elif PLACEHOLDER.match(mod.title or ""):
            mod.title, mod.description = r["module_title"], desc or mod.description
            stats["modules_updated"] += 1
    db.flush()

    for r in yrows:
        url = (r["url"] or "").strip()
        u = urlparse(url)
        if not (u.scheme == "https" and u.netloc in ("www.youtube.com", "youtube.com") and u.path == "/results"):
            continue  # only YouTube search URLs are accepted
        sem = _int(r["semester"])
        sub = get_sub(r["branch"], sem, r["subject_code"])
        if not sub:
            continue
        key = "yt:" + hashlib.md5(url.encode()).hexdigest()[:20]
        if db.query(SubjectResource).filter(SubjectResource.subject_id == sub.id, SubjectResource.drive_id == key).first():
            continue
        mno = _int(r["module_no"])
        mod = db.query(Module).filter(Module.subject_id == sub.id, Module.module_number == mno, Module.is_deleted == False).first() if mno else None
        db.add(SubjectResource(subject_id=sub.id, module_id=mod.id if mod else None, kind="youtube_search",
                               title=r["label"][:300], link_type="ytsearch", drive_id=key, url=url))
        stats["youtube"] += 1
    db.commit()
    fill_missing_modules(db, stats)
    log.info("modules_yt_loader: %s", {k: (v if not isinstance(v, list) else len(v)) for k, v in stats.items()})
    return stats


if __name__ == "__main__":  # pragma: no cover
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from app.core.database import SessionLocal
    d = SessionLocal()
    try:
        print(load_modules_yt(d))
    finally:
        d.close()
