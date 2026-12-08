"""Top-bar search: ranked results while typing, browsable options when the box is empty."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import CareerGoal, Drive, FreeOpportunity, Module, NoteResource, QuestionItem, Skill, Subject
from .scheduler import today_ist
from .search_rank import score
from .subject_policy import is_module_free

TYPES = ("subject", "module", "skill", "company", "goal", "opportunity", "note", "question")


def _published(db: Session, model):
    return db.query(model).filter(model.is_deleted == False, model.status == "Published")  # noqa: E712


def run_search(db: Session, prof, q: str = "", kind: str = "all") -> dict:
    q = q.strip()
    wanted = TYPES if kind not in TYPES else (kind,)
    limit = (5 if kind not in TYPES else 50)
    electives = set(prof.elective_subject_ids or [])

    def mine(s) -> bool:
        return (
            (not prof.scheme_id or s.scheme_id == prof.scheme_id)
            and (not prof.branch_id or s.branch_id == prof.branch_id)
            and (not prof.semester or s.semester == prof.semester)
            and (not s.is_elective or s.id in electives)
        )

    # One entry per subject code (the same subject exists once per branch); the student's own copy wins.
    by_code: dict[str, Subject] = {}
    for s in _published(db, Subject).all():
        key = (s.code or str(s.id)).upper()
        if key not in by_code or (mine(s) and not mine(by_code[key])):
            by_code[key] = s
    subjects = {s.id: s for s in by_code.values()}

    def ranked(rows: list[tuple[int, str, dict]]) -> list[dict]:
        # best score first, then alphabetical
        rows.sort(key=lambda r: (-r[0], r[1].lower()))
        return [r[2] for r in rows[:limit]]

    def add(rows, name, item, code="", extra="", boost=0):
        sc = score(q, name, code, extra) if q else 1
        if sc:
            rows.append((sc + boost, name, item))

    out: dict[str, list[dict]] = {}

    if "subject" in wanted:
        rows = []
        for s in subjects.values():
            add(rows, s.name, {
                "id": s.id, "title": s.name, "subtitle": f"{s.code} · Semester {s.semester}",
                "to": f"/study?subject={s.id}",
            }, code=s.code, boost=5 if mine(s) else 0)
        out["subject"] = ranked(rows)

    if "module" in wanted:
        rows = []
        for m in _published(db, Module).all():
            s = subjects.get(m.subject_id)
            if not s or is_module_free(s.subject_type, s.name):
                continue
            # with an empty box only the student's own chapters are offered
            if not q and not mine(s):
                continue
            add(rows, m.title, {
                "id": m.id, "title": m.title, "subtitle": f"Module {m.module_number} · {s.code} {s.name}",
                "to": f"/study?subject={s.id}&module={m.id}",
            }, extra=f"module {m.module_number} {s.name} {s.code} {' '.join(map(str, m.topics or []))}",
                boost=5 if mine(s) else 0)
        out["module"] = ranked(rows)

    if "skill" in wanted:
        rows = []
        for k in _published(db, Skill).all():
            add(rows, k.name, {
                "id": k.id, "title": k.name, "subtitle": k.category, "to": f"/skills?skill={k.id}",
            }, extra=k.category)
        out["skill"] = ranked(rows)

    if "company" in wanted:
        query = _published(db, Drive)
        if prof.college_id:
            query = query.filter(Drive.college_id == prof.college_id)
        rows = []
        for d in query.all():
            add(rows, d.company_name, {
                "id": d.id, "title": d.company_name, "subtitle": f"On-campus · {d.role}",
                "to": f"/jobs?tab=0&drive={d.id}",
            }, extra=f"{d.role} {d.domain} {' '.join(map(str, d.skills_text or []))}")
        out["company"] = ranked(rows)

    if "goal" in wanted:
        rows = []
        for g in _published(db, CareerGoal).all():
            add(rows, g.name, {
                "id": g.id, "title": g.name, "subtitle": "Courses for this career goal", "to": f"/courses?goal={g.id}",
            })
        out["goal"] = ranked(rows)

    if "opportunity" in wanted:
        today = today_ist().isoformat()
        rows = []
        for o in db.query(FreeOpportunity).filter(FreeOpportunity.is_hidden == False).all():  # noqa: E712
            if o.deadline and o.deadline < today:
                continue
            add(rows, o.title, {
                "id": o.id, "title": o.title, "subtitle": f"{o.kind.title()} · {o.provider}", "href": o.url,
            }, extra=f"{o.provider} {o.kind} {' '.join(map(str, o.skills or []))}")
        out["opportunity"] = ranked(rows)

    # Notes and past questions can be huge, so they are searched only once something is typed.
    if q and len(q) >= 2 and subjects:
        term = f"%{q}%"
        ids = list(subjects)
        if "note" in wanted:
            notes = (
                _published(db, NoteResource)
                .with_entities(NoteResource.id, NoteResource.title, NoteResource.subject_id, NoteResource.module_id)
                .filter(NoteResource.subject_id.in_(ids), NoteResource.title.ilike(term) | NoteResource.extracted_text.ilike(term))
                .limit(limit).all()
            )
            out["note"] = [{
                "id": n.id, "title": n.title, "subtitle": subjects[n.subject_id].name,
                "to": f"/study?subject={n.subject_id}&module={n.module_id}",
            } for n in notes]
        if "question" in wanted:
            questions = _published(db, QuestionItem).filter(
                QuestionItem.subject_id.in_(ids), QuestionItem.text.ilike(term)
            ).limit(limit).all()
            out["question"] = [{
                "id": x.id, "title": x.text, "subtitle": f"{subjects[x.subject_id].name} · {x.marks} marks",
                "to": f"/study?subject={x.subject_id}&view=papers",
            } for x in questions]

    return {"results": [{"type": t, **item} for t in TYPES for item in out.get(t, [])]}
