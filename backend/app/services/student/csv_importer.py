"""Admin CSV import (feature C): finds the dataset spec, runs a dry run or the real import."""
from sqlalchemy.orm import Session

from app.core.csv_common import DatasetSpec, ImportReport, run_import
from app.services.academics.csv_loader import DATASETS as ACADEMICS
from app.services.learning.csv_loader import DATASETS as LEARNING
from app.services.planning.csv_loader import DATASETS as PLANNING
from app.services.student.csv_loader import DATASETS as STUDENT

# Order matters for scripts/import_csv.py: parents before children.
IMPORT_ORDER = [
    "skills", "subjects", "subject_modules", "career_goals", "career_goal_skills", "subject_skill_map",
    "prerequisites", "quiz_questions", "subject_links", "vtu_official_links", "link_check_log",
    "projects", "project_skills", "courses", "exam_calendar", "assessment_rules",
]


def all_datasets() -> dict[str, DatasetSpec]:
    merged: dict[str, DatasetSpec] = {}
    for group in (ACADEMICS, STUDENT, LEARNING, PLANNING):
        merged.update(group)
    return merged


def list_datasets() -> list[dict]:
    specs = all_datasets()
    names = [n for n in IMPORT_ORDER if n in specs] + sorted(set(specs) - set(IMPORT_ORDER))
    return [{"name": n, "required_columns": specs[n].all_required} for n in names]


def get_spec(name: str) -> DatasetSpec | None:
    return all_datasets().get(name)


def dry_run(db: Session, name: str, content: bytes) -> ImportReport:
    return run_import(all_datasets()[name], db, content, commit=False)


def commit(db: Session, name: str, content: bytes) -> ImportReport:
    return run_import(all_datasets()[name], db, content, commit=True)
