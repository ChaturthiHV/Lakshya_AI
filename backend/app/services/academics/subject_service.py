import uuid
from datetime import date

from sqlalchemy import distinct, select
from sqlalchemy.orm import Session

from app.contracts.academics_contract import SubjectDTO
from app.models.academics.subject import Subject, SubjectInput, SubjectModule
from app.schemas.academics.subject import SubjectInputsIn
from app.services.academics import skill_mapping_service


class SubjectError(Exception):
    pass


def list_branches(db: Session) -> list[dict]:
    rows = db.execute(select(Subject.branch_code, Subject.branch_name).distinct().order_by(Subject.branch_code)).all()
    seen: dict[str, str] = {}
    for code, name in rows:
        seen.setdefault(code, name or code)
    return [{"code": c, "name": n, "supported": True} for c, n in seen.items()]


def branch_exists(db: Session, code: str) -> bool:
    return db.scalar(select(Subject.subject_id).where(Subject.branch_code == code.upper()).limit(1)) is not None


def subjects_for_student(db: Session, branch: str | None, semester: int | None) -> list[Subject]:
    if not branch or not semester:
        return []
    return list(
        db.scalars(
            select(Subject)
            .where(Subject.branch_code == branch.upper(), Subject.semester == semester)
            .order_by(Subject.code)
        )
    )


def _dto(s: Subject, inp: SubjectInput | None, skill_ids: list[str]) -> SubjectDTO:
    return SubjectDTO(
        subject_id=s.subject_id, code=s.code, name=s.name, credits=s.credits, type=s.type, scheme_year=s.scheme_year,
        difficulty=inp.difficulty if inp else None,
        internal_score=inp.internal_score if inp else None,
        assignment_score=inp.assignment_score if inp else None,
        exam_date=inp.exam_date if inp else None,
        internal_date=inp.internal_date if inp else None,
        assignment_date=inp.assignment_date if inp else None,
        skill_ids=skill_ids,
    )


def subject_dtos(db: Session, user_id: uuid.UUID, branch: str | None, semester: int | None) -> list[SubjectDTO]:
    subjects = subjects_for_student(db, branch, semester)
    ids = [s.subject_id for s in subjects]
    inputs = {i.subject_id: i for i in db.scalars(select(SubjectInput).where(SubjectInput.user_id == user_id, SubjectInput.subject_id.in_(ids)))} if ids else {}
    skills = skill_mapping_service.skills_for_subjects(db, ids)
    return [_dto(s, inputs.get(s.subject_id), skills[s.subject_id]) for s in subjects]


def subjects_out(db: Session, user_id: uuid.UUID, branch: str | None, semester: int | None) -> list[dict]:
    dtos = subject_dtos(db, user_id, branch, semester)
    ids = [d.subject_id for d in dtos]
    modules: dict[str, list[dict]] = {i: [] for i in ids}
    if ids:
        for m in db.scalars(select(SubjectModule).where(SubjectModule.subject_id.in_(ids)).order_by(SubjectModule.module_no)):
            modules[m.subject_id].append({"module_no": m.module_no, "module_title": m.title})
    return [_out(d, modules[d.subject_id]) for d in dtos]


def _out(d: SubjectDTO, modules: list[dict]) -> dict:
    iso = lambda x: x.isoformat() if x else None  # noqa: E731
    return {
        "subject_id": d.subject_id, "code": d.code, "name": d.name, "credits": d.credits, "type": d.type,
        "scheme_year": d.scheme_year, "difficulty": d.difficulty, "exam_date": iso(d.exam_date),
        "internal_score": d.internal_score, "assignment_score": d.assignment_score,
        "internal_date": iso(d.internal_date), "assignment_date": iso(d.assignment_date), "modules": modules,
    }


def save_inputs(db: Session, user_id: uuid.UUID, branch: str | None, semester: int | None, subject_id: str, data: SubjectInputsIn) -> dict:
    subject = db.get(Subject, subject_id)
    if subject is None or subject not in subjects_for_student(db, branch, semester):
        raise SubjectError("This subject is not part of your branch and semester.")
    row = db.get(SubjectInput, (user_id, subject_id)) or SubjectInput(user_id=user_id, subject_id=subject_id)
    for f in ("difficulty", "internal_score", "assignment_score", "exam_date", "internal_date", "assignment_date"):
        setattr(row, f, getattr(data, f))
    db.add(row)
    db.commit()
    from app.services.planning import public as planning

    planning.invalidate_future_plan(db, user_id)  # dates and scores feed the plan
    skills = skill_mapping_service.skills_for_subjects(db, [subject_id])[subject_id]
    return _out(_dto(subject, row, skills), [])
