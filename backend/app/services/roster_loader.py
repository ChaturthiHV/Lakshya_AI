"""Load data/csv/05_student_roster.csv into the student_roster table (idempotent)."""
from __future__ import annotations

import csv
from pathlib import Path

from sqlalchemy.orm import Session

from ..models import StudentRoster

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
    added = 0
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            email = r["email"].strip().lower()
            usn = r["usn"].strip()
            if not email or not usn or "not given" in usn.lower() or email in existing:
                continue
            db.add(StudentRoster(
                batch_year=int(r["batch_year"]), semester=int(r["semester"]), branch=r["branch"],
                usn=usn, name=r["name"], phone=r["phone"], email=email,
            ))
            existing.add(email)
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
