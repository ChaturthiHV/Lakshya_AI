"""Student Academic features (S4-S19): subjects, Drive viewer, AI explain/quiz/translate, question bank, bookmarks, reports."""

from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import get_db
from ..core.security import get_current_user
from ..models import (
    Bookmark,
    Module,
    NoteResource,
    SubjectResource,
    QuestionItem,
    QuestionPaper,
    Skill,
    StudentProfile,
    StudentReport,
    StudentSubjectState,
    Subject,
    SubjectSkillMap,
    User,
    YouTubeLink,
)
from ..services.ai_service import (
    AI_LABEL,
    explain_module_concept,
    generate_module_quiz,
    grade_short_answer,
    translate_note_text,
)
from ..services.graph_matching import group_question_bank_by_module
from ..services.parsers import build_drive_urls, build_youtube_embed_url
from ..services.scheduler import PlannerConfig, compute_subject_priority
from .deps import limiter

router = APIRouter(prefix="/api/student/academic", tags=["student-academic"])


def _planner_cfg() -> PlannerConfig:
    s = get_settings()
    return PlannerConfig(
        w_urgency=s.w_urgency,
        w_difficulty=s.w_difficulty,
        w_weakness=s.w_weakness,
        w_pending=s.w_pending,
    )


def _get_profile(db: Session, user: User) -> StudentProfile:
    prof = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    if not prof:
        raise HTTPException(status_code=404, detail="Student profile not found")
    return prof


class SubjectInputReq(BaseModel):
    difficulty: Optional[str] = None
    internal_marks: Optional[float] = Field(default=None, ge=0, le=100)
    exam_date: Optional[str] = None


class ModuleToggleReq(BaseModel):
    module_id: int
    completed: bool


class ExplainReq(BaseModel):
    module_id: int
    topic: str = Field(min_length=1, max_length=200)


class QuizSubmitReq(BaseModel):
    module_id: int
    answers: dict[str, str]  # question_id -> student answer


class TranslateReq(BaseModel):
    module_id: int
    language: str
    keep_tech_terms: bool = True


class DoubtChatReq(BaseModel):
    subject_id: int
    question: str = Field(min_length=2, max_length=500)


class AnswerCheckReq(BaseModel):
    question_id: int
    answer: str


class BookmarkReq(BaseModel):
    item_type: str  # subject | note | question
    item_id: int
    title: str


class ReportReq(BaseModel):
    target_type: str  # ai_answer | translation | note | youtube | quiz | opening
    target_id: Optional[int] = None
    summary: str = Field(min_length=3, max_length=300)
    details: str = ""


@router.get("/subjects")
def list_my_subjects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """S4: Subjects auto-loaded for chosen scheme, branch, semester + selected electives."""
    prof = _get_profile(db, user)
    q = db.query(Subject).filter(Subject.is_deleted == False, Subject.status == "Published")
    if prof.scheme_id:
        q = q.filter(Subject.scheme_id == prof.scheme_id)
    if prof.branch_id:
        q = q.filter(Subject.branch_id == prof.branch_id)
    if prof.semester:
        q = q.filter(Subject.semester == prof.semester)
    subjects = q.all()
    if not subjects:
        subjects = db.query(Subject).filter(Subject.is_deleted == False, Subject.status == "Published").all()

    elective_set = set(prof.elective_subject_ids or [])
    visible = [s for s in subjects if not s.is_elective or s.id in elective_set]

    states = {
        st.subject_id: st
        for st in db.query(StudentSubjectState).filter(StudentSubjectState.user_id == user.id).all()
    }
    cfg = _planner_cfg()

    out = []
    for sub in visible:
        mods = (
            db.query(Module)
            .filter(Module.subject_id == sub.id, Module.is_deleted == False, Module.status == "Published")
            .order_by(Module.module_number)
            .all()
        )
        st = states.get(sub.id)
        done_ids = set(st.completed_module_ids if st else [])
        diff = st.difficulty if st else "Medium"
        marks = st.internal_marks if st else None
        exam = (st.exam_date if st and st.exam_date else sub.exam_date)
        weak_topics = st.weak_topics if st else []
        quiz_acc = st.quiz_accuracy if st else None

        score = compute_subject_priority(
            difficulty=diff,
            internal_marks=marks,
            exam_date=exam,
            total_modules=len(mods),
            completed_modules=len([m for m in mods if m.id in done_ids]),
            weak_topics_count=len(weak_topics),
            quiz_accuracy=quiz_acc,
            cfg=cfg,
        )

        # Skill bridge (S19)
        bridge_rows = (
            db.query(SubjectSkillMap, Skill)
            .join(Skill, Skill.id == SubjectSkillMap.skill_id)
            .filter(SubjectSkillMap.subject_id == sub.id, SubjectSkillMap.is_deleted == False)
            .all()
        )
        skill_bridges = [
            {
                "skill_id": sk.id,
                "skill_name": sk.name,
                "suggested_level": mp.suggested_level,
                "label": f"{sub.name} builds your {sk.name} skill",
            }
            for mp, sk in bridge_rows
        ]

        out.append({
            "id": sub.id,
            "code": sub.code,
            "name": sub.name,
            "credits": sub.credits,
            "description": sub.description,
            "subject_type": sub.subject_type,
            "is_elective": sub.is_elective,
            "difficulty": diff,
            "internal_marks": marks,
            "exam_date": exam,
            "priority_score": score,
            "weak_topics": weak_topics,
            "quiz_accuracy": quiz_acc,
            "completed_module_ids": list(done_ids),
            "modules_total": len(mods),
            "modules_done": len([m for m in mods if m.id in done_ids]),
            "skill_bridges": skill_bridges,
        })

    out.sort(key=lambda x: -x["priority_score"])
    return out


def _resource_urls(rsc: SubjectResource) -> dict:
    """Clean viewer/open URLs built from the Drive ID (no tracking params from the pasted link)."""
    i = rsc.drive_id
    if rsc.link_type == "ytsearch":
        return {"open_url": rsc.url, "preview_url": None, "download_url": None}
    if rsc.link_type == "folder":
        return {"open_url": f"https://drive.google.com/drive/folders/{i}", "preview_url": None, "download_url": None}
    if rsc.link_type == "gdoc":
        return {"open_url": f"https://docs.google.com/document/d/{i}/edit", "preview_url": f"https://docs.google.com/document/d/{i}/preview", "download_url": f"https://docs.google.com/document/d/{i}/export?format=pdf"}
    if rsc.link_type == "gslides":
        return {"open_url": f"https://docs.google.com/presentation/d/{i}/edit", "preview_url": f"https://docs.google.com/presentation/d/{i}/preview", "download_url": f"https://docs.google.com/presentation/d/{i}/export/pdf"}
    urls = build_drive_urls(i)
    return {"open_url": f"https://drive.google.com/file/d/{i}/view", **urls}


@router.get("/subjects/{subject_id}")
def get_subject_detail(subject_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """S5-S8, S12: Modules, Drive viewer/download URLs, YouTube embeds, and question bank per module."""
    sub = db.query(Subject).filter(Subject.id == subject_id, Subject.is_deleted == False, Subject.status == "Published").first()
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")

    st = db.query(StudentSubjectState).filter(
        StudentSubjectState.user_id == user.id, StudentSubjectState.subject_id == subject_id
    ).first()
    done_ids = set(st.completed_module_ids if st else [])

    mods = (
        db.query(Module)
        .filter(Module.subject_id == subject_id, Module.is_deleted == False, Module.status == "Published")
        .order_by(Module.module_number)
        .all()
    )
    notes = (
        db.query(NoteResource)
        .filter(NoteResource.subject_id == subject_id, NoteResource.is_deleted == False, NoteResource.status == "Published")
        .all()
    )
    videos = (
        db.query(YouTubeLink)
        .filter(YouTubeLink.subject_id == subject_id, YouTubeLink.is_deleted == False, YouTubeLink.status == "Published")
        .all()
    )
    papers = (
        db.query(QuestionPaper)
        .filter(QuestionPaper.subject_id == subject_id, QuestionPaper.is_deleted == False, QuestionPaper.status == "Published")
        .all()
    )
    res_rows = (
        db.query(SubjectResource)
        .filter(SubjectResource.subject_id == subject_id, SubjectResource.is_deleted == False, SubjectResource.status == "Published")
        .order_by(SubjectResource.kind, SubjectResource.id)
        .all()
    )
    paper_map = {p.id: f"{p.exam_month} {p.exam_year}" for p in papers}
    mod_num_map = {m.id: m.module_number for m in mods}

    q_items = (
        db.query(QuestionItem)
        .filter(QuestionItem.subject_id == subject_id, QuestionItem.is_deleted == False, QuestionItem.status == "Published")
        .all()
    )
    q_bank = group_question_bank_by_module([
        {
            "id": q.id,
            "module_number": mod_num_map.get(q.module_id, 1),
            "q_number": q.q_number,
            "part": q.part,
            "text": q.text,
            "marks": q.marks,
            "topic": q.topic,
            "exam_label": paper_map.get(q.paper_id, ""),
        }
        for q in q_items
    ])

    return {
        "id": sub.id,
        "code": sub.code,
        "name": sub.name,
        "credits": sub.credits,
        "description": sub.description,
        "subject_type": sub.subject_type,
        "difficulty": st.difficulty if st else "Medium",
        "internal_marks": st.internal_marks if st else None,
        "exam_date": (st.exam_date if st and st.exam_date else sub.exam_date),
        "weak_topics": st.weak_topics if st else [],
        "modules": [
            {
                "id": m.id,
                "module_number": m.module_number,
                "title": m.title,
                "description": m.description,
                "topics": m.topics,
                "estimated_hours": m.estimated_hours,
                "done": m.id in done_ids,
                "notes": [
                    {
                        "id": n.id,
                        "title": n.title,
                        "diagram_note": n.diagram_note,
                        "has_extracted_text": bool(n.extracted_text.strip()),
                        "link_healthy": n.link_healthy,
                        **build_drive_urls(n.drive_file_id),
                    }
                    for n in notes
                    if n.module_id == m.id
                ],
                "videos": [
                    {
                        "id": v.id,
                        "title": v.title,
                        "embed_url": build_youtube_embed_url(v.video_id),
                        "link_healthy": v.link_healthy,
                    }
                    for v in videos
                    if v.module_id == m.id
                ],
            }
            for m in mods
        ],
        "question_papers": [
            {
                "id": p.id,
                "title": p.title,
                "exam_month": p.exam_month,
                "exam_year": p.exam_year,
                **build_drive_urls(p.drive_file_id),
            }
            for p in papers
        ],
        "question_bank": q_bank,
        "resources": [
            {
                "id": rsc.id,
                "kind": rsc.kind,
                "title": rsc.title,
                "link_type": rsc.link_type,
                "module_number": mod_num_map.get(rsc.module_id),
                **_resource_urls(rsc),
            }
            for rsc in res_rows
        ],
    }


@router.put("/subjects/{subject_id}/inputs")
def update_subject_inputs(
    subject_id: int,
    req: SubjectInputReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = db.get(Subject, subject_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")
    st = db.query(StudentSubjectState).filter(
        StudentSubjectState.user_id == user.id, StudentSubjectState.subject_id == subject_id
    ).first()
    if not st:
        st = StudentSubjectState(user_id=user.id, subject_id=subject_id)
        db.add(st)
    if req.difficulty in ("Easy", "Medium", "Hard"):
        st.difficulty = req.difficulty
    if req.internal_marks is not None:
        st.internal_marks = req.internal_marks
    if req.exam_date is not None:
        st.exam_date = req.exam_date or None
    db.commit()
    return {"updated": True, "subject_id": subject_id}


@router.put("/subjects/{subject_id}/modules/toggle")
def toggle_module_completion(
    subject_id: int,
    req: ModuleToggleReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    st = db.query(StudentSubjectState).filter(
        StudentSubjectState.user_id == user.id, StudentSubjectState.subject_id == subject_id
    ).first()
    if not st:
        st = StudentSubjectState(user_id=user.id, subject_id=subject_id, completed_module_ids=[])
        db.add(st)
    ids = set(st.completed_module_ids or [])
    if req.completed:
        ids.add(req.module_id)
    else:
        ids.discard(req.module_id)
    st.completed_module_ids = sorted(ids)
    db.commit()
    return {"completed_module_ids": st.completed_module_ids}


def _module_note_text(db: Session, module_id: int) -> tuple[Module, str]:
    mod = db.get(Module, module_id)
    if not mod or mod.is_deleted:
        raise HTTPException(status_code=404, detail="Module not found")
    notes = db.query(NoteResource).filter(
        NoteResource.module_id == module_id, NoteResource.is_deleted == False, NoteResource.status == "Published"
    ).all()
    text = "\n\n".join(n.extracted_text for n in notes if n.extracted_text.strip())
    if not text:
        text = f"{mod.title}. {mod.description}. Topics: {', '.join(mod.topics or [])}."
    return mod, text


@router.post("/ai/explain")
@limiter.limit("30/minute")
async def ai_explain_concept(
    request: Request,
    req: ExplainReq = Body(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prof = _get_profile(db, user)
    mod, text = _module_note_text(db, req.module_id)
    return await explain_module_concept(db, user.pseudonym_id, prof.ai_enabled, mod.module_number, req.topic, text)


@router.get("/ai/quiz/{module_id}")
@limiter.limit("25/minute")
async def get_module_quiz(
    request: Request,
    module_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prof = _get_profile(db, user)
    mod, text = _module_note_text(db, module_id)
    quiz = await generate_module_quiz(db, prof.ai_enabled, mod.id, mod.module_number, mod.title, text)
    # Strip answers before sending to client
    safe_qs = [
        {"id": q["id"], "q_type": q["q_type"], "topic": q.get("topic", mod.title), "prompt": q["prompt"], "options": q.get("options", [])}
        for q in quiz["questions"]
    ]
    return {"module_id": module_id, "source": quiz["source"], "label": quiz["label"], "questions": safe_qs}


@router.post("/ai/quiz/submit")
async def submit_module_quiz(
    req: QuizSubmitReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """S10 + B2: Wrong answers mark topics as weak and boost module priority."""
    prof = _get_profile(db, user)
    mod, text = _module_note_text(db, req.module_id)
    quiz = await generate_module_quiz(db, prof.ai_enabled, mod.id, mod.module_number, mod.title, text)

    correct = 0
    weak: list[str] = []
    details = []
    for q in quiz["questions"]:
        qid = str(q["id"])
        stu_ans = req.answers.get(qid, "").strip()
        if q["q_type"] == "mcq":
            ok = stu_ans.lower() == str(q["answer"]).strip().lower()
            fb = "Correct" if ok else f"Expected: {q['answer']}"
        else:
            res = await grade_short_answer(prof.ai_enabled, q["prompt"], str(q["answer"]), stu_ans, max_marks=5)
            ok = res["passed"]
            fb = res["feedback"]
        if ok:
            correct += 1
        else:
            weak.append(q.get("topic") or mod.title)
        details.append({"id": q["id"], "correct": ok, "feedback": fb})

    total = max(1, len(quiz["questions"]))
    accuracy = round(correct / total * 100, 1)

    st = db.query(StudentSubjectState).filter(
        StudentSubjectState.user_id == user.id, StudentSubjectState.subject_id == mod.subject_id
    ).first()
    if not st:
        st = StudentSubjectState(user_id=user.id, subject_id=mod.subject_id)
        db.add(st)
    existing_weak = set(st.weak_topics or [])
    existing_weak.update(weak)
    st.weak_topics = sorted(existing_weak)
    st.quiz_accuracy = accuracy
    db.commit()

    return {
        "accuracy": accuracy,
        "correct": correct,
        "total": total,
        "weak_topics": st.weak_topics,
        "details": details,
        "boost_note": "Poor quiz topics are marked weak and boost this subject's priority in your plan." if weak else "Great score!",
    }


@router.post("/ai/translate")
@limiter.limit("25/minute")
async def ai_translate_module(
    request: Request,
    req: TranslateReq = Body(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prof = _get_profile(db, user)
    mod, text = _module_note_text(db, req.module_id)
    return await translate_note_text(db, prof.ai_enabled, mod.id, req.language, req.keep_tech_terms, text)


@router.post("/ai/doubt-chat")
async def subject_doubt_chat(req: DoubtChatReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """S13: Doubt chat limited to that subject's saved notes."""
    prof = _get_profile(db, user)
    notes = db.query(NoteResource).filter(
        NoteResource.subject_id == req.subject_id, NoteResource.is_deleted == False, NoteResource.status == "Published"
    ).all()
    combined = "\n".join(f"[Note: {n.title}] {n.extracted_text}" for n in notes if n.extracted_text.strip())
    if not combined:
        return {"answer": "No extracted notes are available for this subject yet.", "label": AI_LABEL}
    res = await explain_module_concept(db, user.pseudonym_id, prof.ai_enabled, 1, req.question, combined[:4500])
    return {"answer": res["explanation"], "source": res["source"], "label": res["label"]}


@router.get("/ai/practice-paper/{subject_id}")
def generate_practice_paper(subject_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """S14: Mock paper in scheme format from the module question bank."""
    sub = db.get(Subject, subject_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")
    items = db.query(QuestionItem).filter(
        QuestionItem.subject_id == subject_id, QuestionItem.is_deleted == False, QuestionItem.status == "Published"
    ).limit(10).all()
    return {
        "subject": sub.name,
        "code": sub.code,
        "format": "VTU 5-Module Pattern (100 marks)",
        "questions": [
            {"q_number": q.q_number, "part": q.part, "text": q.text, "marks": q.marks, "topic": q.topic}
            for q in items
        ],
    }


@router.post("/ai/answer-check")
async def answer_writing_check(req: AnswerCheckReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """S15: Student types an answer to a past question, AI grades it against marks."""
    prof = _get_profile(db, user)
    q = db.get(QuestionItem, req.question_id)
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    return await grade_short_answer(prof.ai_enabled, q.text, q.topic + " " + q.text, req.answer, max_marks=q.marks)


@router.get("/ai/revision-sheet/{module_id}")
def quick_revision_sheet(module_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """S16: One-page summary and flashcards per module."""
    mod, text = _module_note_text(db, module_id)
    topics = mod.topics or [mod.title]
    flashcards = [{"front": t, "back": f"Key concept in {mod.title}: review definitions & examples from Module {mod.module_number}."} for t in topics[:6]]
    return {
        "module_title": mod.title,
        "summary": text[:500],
        "flashcards": flashcards,
        "label": AI_LABEL,
    }


@router.get("/search")
def search_academic(q: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """S17: Search across subjects, notes, and questions."""
    term = f"%{q.strip()}%"
    subs = db.query(Subject).filter(Subject.is_deleted == False, Subject.status == "Published", (Subject.name.ilike(term) | Subject.code.ilike(term))).limit(10).all()
    notes = db.query(NoteResource).filter(NoteResource.is_deleted == False, NoteResource.status == "Published", (NoteResource.title.ilike(term) | NoteResource.extracted_text.ilike(term))).limit(10).all()
    qs = db.query(QuestionItem).filter(QuestionItem.is_deleted == False, QuestionItem.status == "Published", QuestionItem.text.ilike(term)).limit(10).all()
    return {
        "subjects": [{"id": s.id, "code": s.code, "name": s.name} for s in subs],
        "notes": [{"id": n.id, "title": n.title, "subject_id": n.subject_id} for n in notes],
        "questions": [{"id": x.id, "text": x.text, "marks": x.marks, "subject_id": x.subject_id} for x in qs],
    }


@router.get("/bookmarks")
def list_bookmarks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Bookmark).filter(Bookmark.user_id == user.id).all()
    return [{"id": b.id, "item_type": b.item_type, "item_id": b.item_id, "title": b.title} for b in rows]


@router.post("/bookmarks")
def add_bookmark(req: BookmarkReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    bm = Bookmark(user_id=user.id, item_type=req.item_type, item_id=req.item_id, title=req.title)
    db.add(bm)
    db.commit()
    db.refresh(bm)
    return {"id": bm.id, "item_type": bm.item_type, "item_id": bm.item_id, "title": bm.title}


@router.delete("/bookmarks/{bookmark_id}")
def delete_bookmark(bookmark_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    bm = db.query(Bookmark).filter(Bookmark.id == bookmark_id, Bookmark.user_id == user.id).first()
    if bm:
        db.delete(bm)
        db.commit()
    return {"deleted": True}


@router.post("/reports")
def submit_report(req: ReportReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """S18: 'This is wrong' report button on AI answers, translations, notes, and links."""
    rep = StudentReport(
        user_id=user.id,
        target_type=req.target_type,
        target_id=req.target_id,
        summary=req.summary,
        details=req.details,
        status="open",
    )
    db.add(rep)
    db.commit()
    db.refresh(rep)
    return {"reported": True, "id": rep.id}
