"""One-off fixes for duplicate / mislabeled demo subjects created by seed.py.

seed.py invents CSE sem-4 subjects with wrong codes (Operating Systems as BCS401, ADA as BCS402,
Software Engineering as BCS405). Real VTU 2022: OS is BCS303 (sem 3), ADA is BCS401, and Software
Engineering is BCS501 (sem 5). The wrong copies are hidden (restorable) and the ADA code is fixed.
Idempotent; subjects an admin edited by hand are left alone.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import Branch, EditHistory, Subject

log = logging.getLogger(__name__)


def cleanup_duplicate_subjects(db: Session) -> dict:
    cse = db.query(Branch).filter(Branch.code == "CSE", Branch.is_deleted == False).first()  # noqa: E712
    if not cse:
        return {"hidden": 0, "recoded": 0}
    edited = {rid for (rid,) in db.query(EditHistory.record_id)
              .filter(EditHistory.table_name == "subjects", EditHistory.action == "edit").all()}
    rows = db.query(Subject).filter(Subject.branch_id == cse.id, Subject.semester == 4, Subject.is_deleted == False).all()  # noqa: E712
    hidden = recoded = 0
    for s in rows:
        if s.id in edited:
            continue
        n = s.name.lower()
        if (s.code == "BCS401" and "operating systems" in n) or (s.code == "BCS405" and "software engineering" in n):
            s.is_deleted, s.deleted_at, s.status = True, datetime.now(timezone.utc), "Hidden"
            hidden += 1
    db.flush()
    for s in rows:
        if s.id not in edited and not s.is_deleted and s.code == "BCS402" and "algorithms" in s.name.lower():
            s.code, s.credits = "BCS401", 3
            recoded += 1
    db.commit()
    if hidden or recoded:
        log.info("subject_cleanup: hid %d duplicate(s), recoded %d", hidden, recoded)
    return {"hidden": hidden, "recoded": recoded}
