"""Load Drive notes/resources (data/notes_mapping/import_by_branch.csv) into subjects, modules and resources.

Idempotent: safe to run on every startup. Run by hand with:
    python -m app.services.notes_loader
Rules
- Subject is found/created per (VTU scheme, branch, semester, code). Existing subjects whose name does not
  resemble the sheet's name are left untouched and reported as conflicts (no silent renames).
- Module-tagged single Drive files become NoteResource rows (inline viewer + download).
- Everything else (question banks, papers, textbooks, lab files, folders, Google Docs/Slides, unnumbered notes)
  becomes a SubjectResource row shown under "More resources".
- Rows are Published so students see them. Imported subjects are not marked elective (the app has no elective picker yet).
"""
from __future__ import annotations

import csv
import logging
import re
from pathlib import Path

from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from ..models import Module, NoteResource, Subject, SubjectResource
from .subject_policy import default_priority, is_excluded, is_module_free

log = logging.getLogger(__name__)
CSV_PATH = Path(__file__).resolve().parents[3] / "data" / "notes_mapping" / "import_by_branch.csv"
NOTE_KINDS = {"notes"}


def _subject_type(code: str, name: str) -> str:
    c = code.upper()
    n = name.lower()
    if any(k in n for k in ("yoga", "nss", "physical education")) or re.match(r"^B(YOK|NSK|PEK)\d{3}", c):
        return "Non-credit"
    if "lab" in n or re.match(r"^[A-Z]+L\d{3}", c):
        return "Lab"
    return "Theory"


def _ensure_modules(db: Session, sub: Subject) -> dict[int, Module]:
    if is_module_free(sub.subject_type, sub.name):
        return {}  # labs, projects, internships and NSS/Yoga keep only additional resources
    mods = {m.module_number: m for m in db.query(Module).filter(Module.subject_id == sub.id, Module.is_deleted == False).all()}
    if mods:
        return mods
    spec = [(1, "Lab programs")] if sub.subject_type == "Lab" else [(n, f"Module {n}") for n in range(1, 6)]
    for n, title in spec:
        m = Module(subject_id=sub.id, module_number=n, title=title, description="", topics=[], estimated_hours=4.0)
        db.add(m)
        mods[n] = m
    db.flush()
    return mods


def load_notes_catalog(db: Session, csv_path: Path | str | None = None) -> dict:
    from seed import ensure_roster_branches  # local import: seed lives next to app/

    path = Path(csv_path) if csv_path else CSV_PATH
    stats = {"subjects": 0, "notes": 0, "resources": 0, "conflicts": [], "skipped_branch": set()}
    if not path.exists():
        log.warning("notes_loader: %s not found, nothing loaded", path)
        return stats
    branches = ensure_roster_branches(db)
    if not branches:
        return stats
    scheme_id = next(iter(branches.values())).scheme_id

    cache: dict[tuple, Subject | None] = {}
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    for r in rows:
        br = branches.get(r["branch"].strip())
        if not br:
            stats["skipped_branch"].add(r["branch"])
            continue
        sem = int(float(r["semester"])) if r["semester"].strip() else None
        code, name = r["subject_code"].strip(), r["subject_name"].strip()
        if not (code and sem):
            continue
        if is_excluded(r["branch"].strip(), sem, code):
            continue  # e.g. CSE sem 5 has no Unix System Programming / Distributed Systems
        key = (br.id, sem, code)
        if key not in cache:
            sub = db.query(Subject).filter(
                Subject.scheme_id == scheme_id, Subject.branch_id == br.id, Subject.semester == sem,
                Subject.code == code, Subject.is_deleted == False).first()
            if sub and fuzz.token_set_ratio(sub.name.lower(), name.lower()) < 55:
                stats["conflicts"].append(f"{r['branch']} sem{sem} {code}: app has '{sub.name}', sheet has '{name}'")
                sub = None
                cache[key] = None
            elif not sub:
                st = _subject_type(code, name)
                sub = Subject(scheme_id=scheme_id, branch_id=br.id, semester=sem, code=code, name=name,
                              credits=0 if st == "Non-credit" else (1 if st == "Lab" else 3),
                              description="", subject_type=st, is_elective=False,
                              priority=default_priority(code, name, st))
                db.add(sub)
                db.flush()
                stats["subjects"] += 1
            if sub:
                cache[key] = sub
                cache[key + ("mods",)] = _ensure_modules(db, sub)
        sub = cache.get(key)
        if not sub:
            continue
        mods = cache[key + ("mods",)]
        did = r["drive_file_id"].strip()
        if not did:
            continue
        mod_no = int(float(r["module_no"])) if r["module_no"].strip() else None
        mod = mods.get(mod_no) if mod_no else None
        kind, ltype, title = r["resource_type"].strip(), r["link_type"].strip(), r["title"].strip()[:200]

        if kind in NOTE_KINDS and ltype == "file" and mod:
            if not db.query(NoteResource).filter(NoteResource.subject_id == sub.id, NoteResource.drive_file_id == did).first():
                db.add(NoteResource(subject_id=sub.id, module_id=mod.id, title=title, drive_file_id=did))
                stats["notes"] += 1
        else:
            if not db.query(SubjectResource).filter(SubjectResource.subject_id == sub.id, SubjectResource.drive_id == did).first():
                db.add(SubjectResource(subject_id=sub.id, module_id=mod.id if mod else None, kind=kind,
                                       title=title, link_type=ltype, drive_id=did))
                stats["resources"] += 1
    db.commit()
    log.info("notes_loader: %s", {k: v for k, v in stats.items() if k != "skipped_branch"})
    return stats


if __name__ == "__main__":  # pragma: no cover
    import sys
    from pathlib import Path as _P
    sys.path.insert(0, str(_P(__file__).resolve().parents[2]))
    from app.core.database import SessionLocal
    d = SessionLocal()
    try:
        print(load_notes_catalog(d))
    finally:
        d.close()
