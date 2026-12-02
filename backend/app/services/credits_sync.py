"""Keep subject credits correct.

Subjects created by the notes loader start with a guessed default (3, or 1 for labs). This applies
the real credits from (1) data/modules_yt/subject_credits.csv (VTU 2022 sem 3-5 core subjects) and
(2) the syllabus workbook export data/modules_yt/modules.csv (sem 5-8). A subject whose name does not
match the sheet is skipped, and a subject an admin edited by hand is never overwritten.
"""
from __future__ import annotations

import csv
import logging
from pathlib import Path

from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from ..models import Branch, EditHistory, Subject

log = logging.getLogger(__name__)
DATA = Path(__file__).resolve().parents[3] / "data" / "modules_yt"


def _rows(name: str) -> list[dict]:
    p = DATA / name
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _int(v) -> int | None:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def sync_credits(db: Session) -> dict:
    admin_edited = {
        rid for (rid,) in db.query(EditHistory.record_id)
        .filter(EditHistory.table_name == "subjects", EditHistory.action == "edit").all()
    }
    branch_code = {b.id: b.code for b in db.query(Branch).all()}
    subjects = db.query(Subject).filter(Subject.is_deleted == False).all()  # noqa: E712

    by_code: dict[str, tuple[int, str]] = {}
    for r in _rows("subject_credits.csv"):
        c = _int(r["credits"])
        if c is not None:
            by_code[r["subject_code"].strip().upper()] = (c, r["name_hint"])

    by_sheet: dict[tuple, tuple[int, str]] = {}
    for r in _rows("modules.csv"):
        c = _int(r.get("credits"))
        if c is None:
            continue
        key = (r["branch"].strip(), _int(r["semester"]), r["subject_code"].strip().upper())
        by_sheet.setdefault(key, (c, r["subject_name"]))

    changed, skipped = [], 0
    for s in subjects:
        if s.id in admin_edited:
            skipped += 1
            continue
        code = s.code.strip().upper()
        target = None
        hit = by_code.get(code)
        if hit and fuzz.token_set_ratio(s.name.lower(), hit[1].lower()) >= 45:
            target = hit[0]
        sh = by_sheet.get((branch_code.get(s.branch_id), s.semester, code))
        if sh and fuzz.token_set_ratio(s.name.lower(), sh[1].lower()) >= 40:
            target = sh[0]  # the syllabus workbook wins for sem 5-8
        if target is not None and target != s.credits:
            changed.append(f"{branch_code.get(s.branch_id)} sem{s.semester} {s.code}: {s.credits} -> {target}")
            s.credits = target
    db.commit()
    log.info("credits_sync: %d changed, %d admin-edited kept", len(changed), skipped)
    return {"changed": len(changed), "kept_admin_edits": skipped, "details": changed}


if __name__ == "__main__":  # pragma: no cover
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from app.core.database import SessionLocal
    d = SessionLocal()
    try:
        print(sync_credits(d))
    finally:
        d.close()
