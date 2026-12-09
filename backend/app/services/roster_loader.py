"""Load data/csv/05_student_roster.csv into the student_roster table (idempotent)."""
from __future__ import annotations

import csv
from pathlib import Path

from sqlalchemy.orm import Session

from ..api.deps import default_scheme_id
from ..models import EditHistory, StudentRoster

ROSTER_CSV = Path(__file__).resolve().parents[3] / "data" / "csv" / "05_student_roster.csv"


def load_roster(db: Session, path: Path = ROSTER_CSV) -> int:
    if not path.exists():
        return 0
    # Clean up any previously loaded placeholder rows missing a valid USN (if unregistered).
    db.query(StudentRoster).filter(
        StudentRoster.registered_user_id.is_(None),
        (StudentRoster.usn == "") | (StudentRoster.usn.ilike("%NOT GIVEN%")),
    ).delete(synchronize_session=False)
    existing = {e for (e,) in db.query(StudentRoster.email).all()}
    existing_usn = {u.strip().upper() for (u,) in db.query(StudentRoster.usn).all()}
    # Students the admin removed or changed in the dashboard must not come back from the CSV.
    for h in db.query(EditHistory).filter(EditHistory.table_name == "student_roster", EditHistory.action.in_(["delete", "edit"])).all():
        old = h.old_value or {}
        if old.get("email"):
            existing.add(str(old["email"]).strip().lower())
        if old.get("usn"):
            existing_usn.add(str(old["usn"]).strip().upper())
    added = 0
    vtu_id = default_scheme_id(db)  # every student starts on VTU 2022; the admin moves a batch to Autonomous 2025
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            email = r["email"].strip().lower()
            usn = r["usn"].strip()
            if not email or not usn or "not given" in usn.lower() or email in existing or usn.upper() in existing_usn:
                continue
            db.add(StudentRoster(
                batch_year=int(r["batch_year"]), semester=int(r["semester"]), branch=r["branch"],
                usn=usn, scheme_id=vtu_id, name=r["name"], phone=r["phone"], email=email,
            ))
            existing.add(email)
            existing_usn.add(usn.upper())
            added += 1
    db.commit()
    return added


if __name__ == "__main__":
    from ..core.database import Base, SessionLocal, engine

    Base.metadata.create_all(bind=engine)
    s = SessionLocal()
    try:
        print("Roster rows added:", load_roster(s))
    finally:
        s.close()
