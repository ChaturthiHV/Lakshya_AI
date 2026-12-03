"""Bulk-load on-campus companies from Campus_Recruiters_2026.xlsx (sheet "Companies").

Columns: S.No | Company | Domain / Industry | Job role(s) | Job description |
         Technical skills required | Other skills

Re-running updates matching rows (same college + company name) instead of duplicating them.
    python -m app.services.campus_recruiters_loader [path/to/file.xlsx]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from sqlalchemy.orm import Session

from ..models import College, Drive

DEFAULT_XLSX = Path(__file__).resolve().parents[2] / "data" / "Campus_Recruiters_2026.xlsx"


def split_skills(text: str) -> list[str]:
    """'Java or Python, SQL, Cloud (AWS/Azure)' -> ['Java or Python', 'SQL', 'Cloud (AWS/Azure)'] (commas inside brackets kept)."""
    parts, depth, cur = [], 0, ""
    for ch in text or "":
        depth += ch == "("
        depth -= ch == ")"
        if ch in ",;" and depth <= 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [re.sub(r"\s+", " ", p).strip() for p in parts if p.strip()]


def load_campus_recruiters(db: Session, xlsx_path: Path | str = DEFAULT_XLSX, college_id: int | None = None) -> dict:
    from openpyxl import load_workbook

    wb = load_workbook(str(xlsx_path), read_only=True, data_only=True)
    ws = wb["Companies"] if "Companies" in wb.sheetnames else wb.active
    if college_id is None:
        college = db.query(College).filter(College.is_deleted == False).order_by(College.id).first()  # noqa: E712
        if not college:
            raise RuntimeError("No college exists yet - run seed.py first.")
        college_id = college.id

    created = updated = 0
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 0 or not row or not row[1]:
            continue
        _, company, domain, role, jd, tech, other = (list(row) + [None] * 7)[:7]
        company, role = str(company).strip(), str(role or "").strip() or "Software Engineer"
        fields = dict(
            role=role,
            domain=str(domain or "").strip(),
            jd_text=str(jd or "").strip(),
            skills_text=split_skills(str(tech or "")),
            other_skills_text=split_skills(str(other or "")),
        )
        d = db.query(Drive).filter(Drive.college_id == college_id, Drive.company_name == company).first()
        if d:
            for k, v in fields.items():
                setattr(d, k, v)
            d.is_deleted, d.deleted_at = False, None
            updated += 1
        else:
            db.add(Drive(college_id=college_id, company_name=company, status="Published", **fields))
            created += 1
    db.commit()
    return {"created": created, "updated": updated}


if __name__ == "__main__":
    from ..core.database import SessionLocal

    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_XLSX
    with SessionLocal() as session:
        print(load_campus_recruiters(session, path))
