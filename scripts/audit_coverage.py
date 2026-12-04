"""Which subjects lack main notes PDFs, and which chapters lack a name/description.

    python scripts/audit_coverage.py        # writes docs/notes_and_modules_coverage.md and .csv

Builds a throw-away SQLite DB with the same seed + loaders the app runs on startup.
"""
import csv, os, re, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
tmp = Path(tempfile.mkdtemp()) / "audit.db"
os.environ["DATABASE_URL"] = f"sqlite:///{tmp}"

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.models import Branch, Module, NoteResource, Subject  # noqa: E402
from app.services.modules_yt_loader import load_modules_yt  # noqa: E402
from app.services.notes_loader import load_notes_catalog  # noqa: E402
from seed import ensure_roster_branches, seed_all  # noqa: E402

Base.metadata.create_all(bind=engine)
db = SessionLocal()
seed_all(db); ensure_roster_branches(db); load_notes_catalog(db); load_modules_yt(db)
PH = re.compile(r"^(Module \d+|Lab programs)$")
NO_NOTES_EXPECTED = re.compile(r"project|internship|mini", re.I)
br = {b.id: b.code for b in db.query(Branch).all()}

rows = []
for s in db.query(Subject).filter(Subject.is_deleted == False).order_by(Subject.branch_id, Subject.semester, Subject.code):  # noqa: E712
    mods = db.query(Module).filter(Module.subject_id == s.id, Module.is_deleted == False).order_by(Module.module_number).all()  # noqa: E712
    notes = db.query(NoteResource).filter(NoteResource.subject_id == s.id, NoteResource.is_deleted == False).all()  # noqa: E712
    with_notes = {m.module_number for m in mods if any(n.module_id == m.id for n in notes)}
    if not notes:
        status = "NO NOTES"
    elif s.subject_type == "Theory" and len(with_notes) < len(mods):
        status = "PARTIAL"
    else:
        status = "OK"
    rows.append({
        "branch": br.get(s.branch_id), "semester": s.semester, "code": s.code, "subject": s.name, "type": s.subject_type,
        "notes_status": status, "notes_files": len(notes),
        "modules_without_notes": ",".join(str(m.module_number) for m in mods if m.module_number not in with_notes) if notes else "all",
        "placeholder_titles": sum(1 for m in mods if PH.match(m.title or "")),
        "missing_descriptions": sum(1 for m in mods if not (m.description or "").strip()),
        "no_notes_expected": bool(NO_NOTES_EXPECTED.search(s.name)),
    })

out_csv = ROOT / "docs" / "notes_and_modules_coverage.csv"
with out_csv.open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

md = ["# Notes & module coverage", ""]
tot = len(rows)
md.append(f"{tot} subjects. Placeholder chapter titles left: {sum(r['placeholder_titles'] for r in rows)}. Chapters without description: {sum(r['missing_descriptions'] for r in rows)}.")
for title, pred in [
    ("Theory subjects with NO main notes PDF", lambda r: r["notes_status"] == "NO NOTES" and r["type"] == "Theory" and not r["no_notes_expected"]),
    ("Theory subjects with notes for only some chapters", lambda r: r["notes_status"] == "PARTIAL"),
    ("Lab / non-credit subjects with no notes file", lambda r: r["notes_status"] == "NO NOTES" and r["type"] != "Theory"),
    ("Project / internship (no notes expected)", lambda r: r["notes_status"] == "NO NOTES" and r["no_notes_expected"]),
]:
    sel = [r for r in rows if pred(r)]
    md += ["", f"## {title} ({len(sel)})", ""]
    for b in sorted({r["branch"] for r in sel}):
        md.append(f"**{b}**")
        for r in sel:
            if r["branch"] == b:
                extra = f" - missing chapters {r['modules_without_notes']}" if r["notes_status"] == "PARTIAL" else ""
                md.append(f"- Sem {r['semester']} {r['code']} {r['subject']}{extra}")
        md.append("")
(ROOT / "docs" / "notes_and_modules_coverage.md").write_text("\n".join(md), encoding="utf-8")
print(f"wrote {out_csv} ({tot} subjects)")
