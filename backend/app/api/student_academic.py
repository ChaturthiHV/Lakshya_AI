"""Student Academic features (S4-S19): subjects, Drive viewer, AI explain/quiz/translate, question bank, bookmarks, reports."""

import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import get_db
from ..core.security import get_current_user
from ..models import (
    AIInteractionHistory,
    Bookmark,
    Module,
    NoteResource,
    QuizAttempt,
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
    ai_health,
    explain_module_concept,
    generate_ai_mock_paper,
    get_last_ai_error,
    is_placeholder_title,
    select_relevant_note_text,
    find_past_questions_online,
    generate_module_flashcards,
    generate_module_quiz,
    grade_short_answer,
    translate_note_text,
)
from ..services.graph_matching import group_question_bank_by_module
from ..services.parsers import build_drive_urls, build_youtube_embed_url
from ..services.scheduler import PlannerConfig, today_ist
from ..services.student_dates import next_date_for_subject, student_academic_events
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
    prof.ai_enabled = True  # AI is built into the app and always on
    return prof


class ModuleToggleReq(BaseModel):
    module_id: int
    completed: bool


class ExplainReq(BaseModel):
    module_id: int
    topic: str = Field(min_length=1, max_length=200)
    refresh: bool = False


class QuizSubmitReq(BaseModel):
    module_id: int
    answers: dict[str, str]  # question_id -> student answer
    attempt_id: Optional[int] = None


class TranslateReq(BaseModel):
    module_id: int
    language: str
    keep_tech_terms: bool = True


class DoubtChatReq(BaseModel):
    subject_id: int
    module_id: int | None = None
    question: str = Field(min_length=2, max_length=500)
    refresh: bool = False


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
    my_events = student_academic_events(db, user.id)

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
        exam = next_date_for_subject(my_events, sub.code, today_ist())
        weak_topics = st.weak_topics if st else []
        quiz_acc = st.quiz_accuracy if st else None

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
            "exam_date": exam,
            "priority": sub.priority,
            "weak_topics": weak_topics,
            "quiz_accuracy": quiz_acc,
            "completed_module_ids": list(done_ids),
            "modules_total": len(mods),
            "modules_done": len([m for m in mods if m.id in done_ids]),
            "skill_bridges": skill_bridges,
        })

    out.sort(key=lambda x: (-x["priority"], x["code"]))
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
        "priority": sub.priority,
        "exam_date": next_date_for_subject(student_academic_events(db, user.id), sub.code, today_ist()),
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
    """Clean note text for a chapter. Pulls missing PDF text from Drive once and stores it."""
    from ..services.drive_text import fetch_drive_pdf_text
    from ..services.parsers import clean_note_text

    mod = db.get(Module, module_id)
    if not mod or mod.is_deleted:
        raise HTTPException(status_code=404, detail="Module not found")
    notes = db.query(NoteResource).filter(
        NoteResource.module_id == module_id, NoteResource.is_deleted == False, NoteResource.status == "Published"
    ).all()
    if not os.getenv("PYTEST_CURRENT_TEST"):
        fetched = 0
        for n in notes:
            if fetched >= 2:  # keep a click fast; the rest are picked up on the next use
                break
            if not (n.extracted_text or "").strip() and n.drive_file_id:
                fetched += 1
                txt = fetch_drive_pdf_text(n.drive_file_id)
                if txt:
                    n.extracted_text = txt
                    db.commit()
    text = "\n\n".join(clean_note_text(n.extracted_text) for n in notes if (n.extracted_text or "").strip())
    if not text.strip():
        sub = db.get(Subject, mod.subject_id)
        real_title = "" if is_placeholder_title(mod.title) else mod.title.strip()
        topics = [t for t in (mod.topics or []) if str(t).strip()]
        parts = [real_title or (sub.name if sub else "")]
        if (mod.description or "").strip():
            parts.append(mod.description.strip())
        if topics:
            parts.append("Topics covered: " + ", ".join(topics) + ".")
        text = ". ".join(p.rstrip(".") for p in parts if p).strip()
        text = f"{text}." if text else ""
    return mod, text


def _log_ai_history(
    db: Session,
    user_id: int,
    feature: str,
    title: str,
    prompt_text: str,
    response_text: str,
    response_json: dict | list | None = None,
    source: str = "",
    ai_used: bool = True,
    subject_id: int | None = None,
    module_id: int | None = None,
    skill_id: int | None = None,
) -> AIInteractionHistory:
    row = AIInteractionHistory(
        user_id=user_id,
        feature=feature,
        subject_id=subject_id,
        module_id=module_id,
        skill_id=skill_id,
        title=title[:250],
        prompt_text=prompt_text,
        response_text=response_text,
        response_json=response_json,
        source=source[:200],
        ai_used=ai_used,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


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
    res = await explain_module_concept(
        db, user.pseudonym_id, prof.ai_enabled, mod.module_number, req.topic, text, refresh=req.refresh
    )
    _log_ai_history(
        db,
        user_id=user.id,
        feature="explain",
        title=f"Explain: {req.topic} (Module {mod.module_number})",
        prompt_text=req.topic,
        response_text=res.get("explanation", ""),
        response_json=res.get("sections"),
        source=res.get("source", ""),
        ai_used=bool(res.get("ai_used", False)),
        subject_id=mod.subject_id,
        module_id=mod.id,
    )
    return res


@router.get("/ai/quiz/{module_id}")
@limiter.limit("25/minute")
async def get_module_quiz(
    request: Request,
    module_id: int,
    count: int = 30,
    refresh: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prof = _get_profile(db, user)
    mod, text = _module_note_text(db, module_id)

    # Collect previously asked prompts from recent attempts on this chapter so questions change
    recent_attempts = (
        db.query(QuizAttempt)
        .filter(
            QuizAttempt.user_id == user.id,
            QuizAttempt.quiz_type == "chapter_quiz",
            QuizAttempt.module_id == module_id,
        )
        .order_by(QuizAttempt.created_at.desc())
        .limit(3)
        .all()
    )
    exclude_prompts: set[str] = set()
    for att in recent_attempts:
        for q in (att.questions_json or []):
            if q.get("prompt"):
                exclude_prompts.add(str(q["prompt"]).strip().lower())

    extra_bank = [
        {"text": qi.text, "topic": qi.topic, "marks": qi.marks}
        for qi in db.query(QuestionItem)
        .filter(QuestionItem.module_id == module_id, QuestionItem.is_deleted == False, QuestionItem.status == "Published")
        .all()
    ]

    attempt_seed = len(recent_attempts) + (100 if refresh else 1)
    quiz = await generate_module_quiz(
        db,
        prof.ai_enabled,
        mod.id,
        mod.module_number,
        mod.title,
        text,
        topics=mod.topics or [mod.title],
        count=count,
        refresh=refresh,
        exclude_prompts=exclude_prompts,
        attempt_seed=attempt_seed,
        extra_bank_questions=extra_bank,
    )

    attempt = QuizAttempt(
        user_id=user.id,
        quiz_type="chapter_quiz",
        subject_id=mod.subject_id,
        module_id=mod.id,
        title=f"Module {mod.module_number}: {mod.title}",
        source=quiz["source"],
        questions_json=quiz["questions"],
        total=len(quiz["questions"]),
        status="in_progress",
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    # Strip answers before sending to client
    safe_qs = [
        {
            "id": q["id"],
            "q_type": q["q_type"],
            "topic": q.get("topic", mod.title),
            "difficulty": q.get("difficulty", "Medium"),
            "prompt": q["prompt"],
            "options": q.get("options", []),
        }
        for q in quiz["questions"]
    ]
    past_completed = (
        db.query(QuizAttempt)
        .filter(
            QuizAttempt.user_id == user.id,
            QuizAttempt.quiz_type == "chapter_quiz",
            QuizAttempt.module_id == module_id,
            QuizAttempt.status == "completed",
        )
        .order_by(QuizAttempt.completed_at.desc())
        .limit(5)
        .all()
    )
    return {
        "attempt_id": attempt.id,
        "module_id": module_id,
        "module_title": mod.title,
        "source": quiz["source"],
        "label": quiz["label"],
        "total_questions": len(safe_qs),
        "questions": safe_qs,
        "past_attempts": [
            {
                "id": p.id,
                "score": p.score,
                "total": p.total,
                "accuracy_pct": p.accuracy_pct,
                "completed_at": p.completed_at.isoformat() if p.completed_at else None,
            }
            for p in past_completed
        ],
    }


@router.post("/ai/quiz/submit")
async def submit_module_quiz(
    req: QuizSubmitReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """S10 + B2: Grades chapter quiz attempt, stores history, marks weak topics, boosts priority."""
    prof = _get_profile(db, user)
    mod, text = _module_note_text(db, req.module_id)

    attempt = None
    if req.attempt_id:
        attempt = db.query(QuizAttempt).filter(
            QuizAttempt.id == req.attempt_id,
            QuizAttempt.user_id == user.id,
            QuizAttempt.module_id == req.module_id,
        ).first()
    if not attempt:
        attempt = (
            db.query(QuizAttempt)
            .filter(
                QuizAttempt.user_id == user.id,
                QuizAttempt.quiz_type == "chapter_quiz",
                QuizAttempt.module_id == req.module_id,
                QuizAttempt.status == "in_progress",
            )
            .order_by(QuizAttempt.created_at.desc())
            .first()
        )

    if attempt and attempt.questions_json:
        questions = attempt.questions_json
        quiz_source = attempt.source
    else:
        quiz = await generate_module_quiz(
            db, prof.ai_enabled, mod.id, mod.module_number, mod.title, text, topics=mod.topics or [mod.title]
        )
        questions = quiz["questions"]
        quiz_source = quiz["source"]
        attempt = QuizAttempt(
            user_id=user.id,
            quiz_type="chapter_quiz",
            subject_id=mod.subject_id,
            module_id=mod.id,
            title=f"Module {mod.module_number}: {mod.title}",
            source=quiz_source,
            questions_json=questions,
            total=len(questions),
        )
        db.add(attempt)

    correct = 0
    weak: list[str] = []
    details = []
    for q in questions:
        qid = str(q["id"])
        stu_ans = (req.answers.get(qid) or "").strip()
        if q.get("q_type", "mcq") == "mcq":
            ok = stu_ans.lower() == str(q["answer"]).strip().lower()
            fb = "Correct" if ok else f"Expected: {q['answer']}"
            if q.get("explanation") and not ok:
                fb = f"{fb} — {q['explanation']}"
        else:
            res = await grade_short_answer(prof.ai_enabled, q["prompt"], str(q["answer"]), stu_ans, max_marks=5)
            ok = res["passed"]
            fb = res["feedback"]
        if ok:
            correct += 1
        else:
            weak.append(q.get("topic") or mod.title)
        details.append({
            "id": q["id"],
            "topic": q.get("topic") or mod.title,
            "prompt": q["prompt"],
            "your_answer": stu_ans,
            "correct_answer": q["answer"],
            "correct": ok,
            "feedback": fb,
        })

    total = max(1, len(questions))
    accuracy = round(correct / total * 100, 1)
    unique_weak = sorted(set(weak))

    attempt.answers_json = req.answers
    attempt.details_json = details
    attempt.score = correct
    attempt.total = total
    attempt.accuracy_pct = accuracy
    attempt.weak_topics = unique_weak
    attempt.status = "completed"
    attempt.completed_at = datetime.now(timezone.utc)

    st = db.query(StudentSubjectState).filter(
        StudentSubjectState.user_id == user.id, StudentSubjectState.subject_id == mod.subject_id
    ).first()
    if not st:
        st = StudentSubjectState(user_id=user.id, subject_id=mod.subject_id)
        db.add(st)
    existing_weak = set(st.weak_topics or [])
    existing_weak.update(unique_weak)
    st.weak_topics = sorted(existing_weak)
    st.quiz_accuracy = accuracy
    db.commit()
    db.refresh(attempt)

    return {
        "attempt_id": attempt.id,
        "accuracy": accuracy,
        "correct": correct,
        "total": total,
        "weak_topics": st.weak_topics,
        "details": details,
        "boost_note": "Weak topics were updated and boost this subject's priority in your plan." if unique_weak else "Great score!",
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
    res = await translate_note_text(db, prof.ai_enabled, mod.id, req.language, req.keep_tech_terms, text)
    _log_ai_history(
        db,
        user_id=user.id,
        feature="translate",
        title=f"Translate Module {mod.module_number} ({req.language})",
        prompt_text=f"{req.language} (keep tech terms: {req.keep_tech_terms})",
        response_text=res.get("translated_text", ""),
        source=req.language,
        ai_used=bool(res.get("ai_used", prof.ai_enabled)),
        subject_id=mod.subject_id,
        module_id=mod.id,
    )
    return res


@router.post("/ai/doubt-chat")
async def subject_doubt_chat(req: DoubtChatReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """S13: Doubt chat limited to that subject's saved notes."""
    prof = _get_profile(db, user)
    chapter_mod = None
    combined = ""
    if req.module_id:
        chapter_mod, chapter_text = _module_note_text(db, req.module_id)
        if chapter_mod.subject_id != req.subject_id:
            raise HTTPException(status_code=404, detail="Chapter not found in this subject")
        combined = chapter_text or ""
    notes = db.query(NoteResource).filter(
        NoteResource.subject_id == req.subject_id, NoteResource.is_deleted == False, NoteResource.status == "Published"
    ).all()
    if not combined.strip():
        combined = "\n".join(f"[Note: {n.title}] {n.extracted_text}" for n in notes if n.extracted_text.strip())
    if not combined:
        mods = db.query(Module).filter(Module.subject_id == req.subject_id, Module.is_deleted == False).all()
        combined = "\n".join(f"Module {m.module_number}: {m.title} ({', '.join(m.topics or [])}) - {m.description}" for m in mods)
    if not combined:
        return {"answer": "No extracted notes are available for this subject yet.", "label": AI_LABEL}
    focused = select_relevant_note_text(combined, req.question)
    res = await explain_module_concept(
        db, user.pseudonym_id, prof.ai_enabled, 0, req.question, focused, mode="doubt", refresh=req.refresh
    )
    _log_ai_history(
        db,
        user_id=user.id,
        feature="doubt_chat",
        title=f"Doubt: {req.question[:120]}",
        prompt_text=req.question,
        response_text=res["explanation"],
        response_json=res.get("sections"),
        source=res["source"],
        ai_used=bool(res.get("ai_used", False)),
        subject_id=req.subject_id,
        module_id=chapter_mod.id if chapter_mod else None,
    )
    return {
        "answer": res["explanation"],
        "sections": res.get("sections"),
        "source": res["source"],
        "label": res["label"],
        "ai_used": bool(res.get("ai_used", False)),
        "fallback_reason": res.get("fallback_reason", ""),
    }


@router.get("/ai/health")
async def ai_health_check(user: User = Depends(get_current_user)):
    """Live test of the AI connection: tells you whether the key works and, if not, exactly why."""
    return await ai_health()


def _bank_for_subject(db: Session, subject_id: int) -> tuple[list[dict], list]:
    """Past-paper questions stored for this subject, grouped by module with repeat counts."""
    mods = db.query(Module).filter(Module.subject_id == subject_id, Module.is_deleted == False, Module.status == "Published").order_by(Module.module_number).all()  # noqa: E712
    mod_num = {m.id: m.module_number for m in mods}
    papers = {p.id: f"{p.exam_month} {p.exam_year}" for p in db.query(QuestionPaper).filter(QuestionPaper.subject_id == subject_id, QuestionPaper.is_deleted == False).all()}  # noqa: E712
    items = db.query(QuestionItem).filter(QuestionItem.subject_id == subject_id, QuestionItem.is_deleted == False, QuestionItem.status == "Published").all()  # noqa: E712
    grouped = group_question_bank_by_module([
        {"id": q.id, "module_number": mod_num.get(q.module_id, 1), "q_number": q.q_number, "part": q.part, "text": q.text,
         "marks": q.marks, "topic": q.topic, "exam_label": papers.get(q.paper_id, "")}
        for q in items
    ])
    return grouped, mods


def _group_web_questions(rows: list[dict]) -> list[dict]:
    return group_question_bank_by_module([
        {"id": f"web-{i}", "module_number": r["module_number"], "q_number": "", "part": "", "text": r["text"],
         "marks": r["marks"], "topic": r["topic"], "exam_label": r.get("exam", "")}
        for i, r in enumerate(rows)
    ])


def _pick_choice(pool: list[dict], target: int = 20) -> list[dict]:
    """Take the most-repeated questions until the choice is worth about `target` marks."""
    chosen, total = [], 0
    while pool and total < target and len(chosen) < 3:
        q = pool.pop(0)
        chosen.append(q)
        total += int(q.get("marks") or 10)
    return chosen


async def _bank_with_web_fallback(db: Session, user: User, sub: Subject, refresh: bool = False) -> dict:
    """Stored past-paper questions first; if there are too few, search the web by subject code."""
    prof = _get_profile(db, user)
    grouped, mods = _bank_for_subject(db, sub.id)
    stored = sum(g["total_questions"] for g in grouped)
    if stored >= 10:
        return {"modules": grouped, "mods": mods, "source": "past_papers", "stored": stored, "web": 0}
    web = await find_past_questions_online(
        db, prof.ai_enabled, sub.code, sub.name,
        [{"number": m.module_number, "title": m.title} for m in mods], refresh=refresh,
    )
    if not web["found"]:
        return {"modules": grouped, "mods": mods, "source": "past_papers" if stored else "none", "stored": stored, "web": 0}
    merged = group_question_bank_by_module(
        [{"id": q["id"], "module_number": g["module_number"], "q_number": q["q_number"], "part": q["part"], "text": q["text"],
          "marks": q["marks"], "topic": q["topic"], "exam_label": (q["years"] or [""])[0]}
         for g in grouped for q in g["questions"]]
        + [{"id": f"web-{i}", "module_number": r["module_number"], "q_number": "", "part": "", "text": r["text"],
            "marks": r["marks"], "topic": r["topic"], "exam_label": r.get("exam", "")} for i, r in enumerate(web["questions"])]
    )
    return {"modules": merged, "mods": mods, "source": "mixed" if stored else "web", "stored": stored, "web": len(web["questions"])}


@router.get("/ai/practice-paper/{subject_id}")
async def generate_practice_paper(
    subject_id: int,
    refresh: bool = False,
    mode: str = "auto",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mock paper. mode=auto: real past-paper questions first, AI writes any module that has none.
    mode=ai: a fresh AI-predicted paper (past questions are only used to see which topics repeat)."""
    sub = db.get(Subject, subject_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")
    prof = _get_profile(db, user)
    if mode == "ai":
        grouped, mods = _bank_for_subject(db, sub.id)
        bank = {"modules": grouped, "mods": mods, "source": "past_papers", "stored": 0, "web": 0}
    else:
        bank = await _bank_with_web_fallback(db, user, sub, refresh)
    title_of = {m.module_number: m.title for m in bank["mods"]}
    mod_numbers = sorted(title_of)[:5] or [1, 2, 3, 4, 5]

    def _part(q: dict) -> dict:
        return {"text": q["text"], "marks": q["marks"], "topic": q.get("topic", ""), "repeat_count": q.get("repeat_count", 1),
                "years": [y for y in q.get("years", []) if y], "ai_generated": False}

    real: dict[int, list[dict]] = {}
    if mode != "ai":
        for g in sorted(bank["modules"], key=lambda x: x["module_number"]):
            pool = [dict(q) for q in g["questions"]]
            choices = [c for c in (_pick_choice(pool), _pick_choice(pool)) if c]
            if choices:
                real[g["module_number"]] = [{"parts": [_part(q) for q in c]} for c in choices]

    missing = [n for n in mod_numbers if n not in real]
    ai_modules: dict[int, list[dict]] = {}
    ai_reason = ""
    if missing:
        known = [
            {"module_number": g["module_number"], "marks": q["marks"], "text": q["text"]}
            for g in bank["modules"] for q in g["questions"]
        ]
        gen = await generate_ai_mock_paper(
            db, prof.ai_enabled, sub.code, sub.name,
            [{"number": m.module_number, "title": m.title, "topics": list(m.topics or [])} for m in bank["mods"]],
            known, module_numbers=missing, refresh=refresh or mode == "ai",
        )
        ai_reason = gen["reason"]
        for n, choices in gen["modules"].items():
            ai_modules[n] = [{"parts": [{**p, "repeat_count": 0, "years": [], "ai_generated": True} for p in c["parts"]]} for c in choices]

    sections = []
    for n in sorted(set(real) | set(ai_modules)):
        raw = real.get(n) or ai_modules.get(n) or []
        choices = []
        for i, c in enumerate(raw):
            choices.append({
                "label": f"Q{2 * len(sections) + i + 1}",
                "marks": sum(int(p.get("marks") or 10) for p in c["parts"]),
                "parts": c["parts"],
            })
        sections.append({"module_number": n, "title": title_of.get(n, ""), "ai_generated": n not in real, "choices": choices})

    if not sections:
        msg = ("No past question papers are uploaded for this subject, none could be found online, and the AI could not write a model paper"
               + (f" ({ai_reason})." if ai_reason else "."))
        return {"subject": sub.name, "code": sub.code, "sections": [], "source": "none", "note": msg, "fallback_reason": ai_reason}

    n_ai = sum(1 for s in sections if s["ai_generated"])
    source = "ai_predicted" if n_ai == len(sections) else ("mixed" if n_ai else bank["source"])
    notes = {
        "past_papers": "Built from past question papers uploaded for this subject. Most repeated questions come first.",
        "mixed": (f"{len(sections) - n_ai} module(s) built from real past-paper questions; {n_ai} module(s) written by AI on the topics that repeat most. "
                  "AI questions are marked, so please verify them."),
        "web": f"No past papers were uploaded, so these questions were found online by subject code {sub.code}. Please verify against your official papers.",
        "ai_predicted": "AI-predicted model paper: new questions in VTU style on the most frequently asked topics. Please verify with your syllabus.",
    }
    return {
        "subject": sub.name, "code": sub.code, "format": "Answer any ONE full question from each module",
        "total_marks": sum(max(c["marks"] for c in s["choices"]) for s in sections),
        "sections": sections, "source": source, "note": notes.get(source, ""), "fallback_reason": ai_reason,
    }


@router.get("/ai/find-past-questions/{subject_id}")
async def find_past_questions(subject_id: int, refresh: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Question bank lookup: stored past questions, plus an online search by subject code when there are too few."""
    sub = db.get(Subject, subject_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")
    bank = await _bank_with_web_fallback(db, user, sub, refresh)
    return {"source": bank["source"], "web_count": bank["web"], "question_bank": bank["modules"]}


@router.post("/ai/answer-check")
async def answer_writing_check(req: AnswerCheckReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """S15: Student types an answer to a past question, AI grades it against marks."""
    prof = _get_profile(db, user)
    q = db.get(QuestionItem, req.question_id)
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    return await grade_short_answer(prof.ai_enabled, q.text, q.topic + " " + q.text, req.answer, max_marks=q.marks)


@router.get("/ai/revision-sheet/{module_id}")
async def quick_revision_sheet(
    module_id: int,
    count: int = 10,
    refresh: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """S16: AI-generated one-page summary and interactive flashcards per module."""
    prof = _get_profile(db, user)
    mod, text = _module_note_text(db, module_id)
    res = await generate_module_flashcards(
        db,
        ai_enabled=prof.ai_enabled,
        module_id=mod.id,
        module_number=mod.module_number,
        module_title=mod.title,
        topics=mod.topics or [mod.title],
        note_text=text,
        count=max(4, min(20, count)),
        refresh=refresh,
    )
    _log_ai_history(
        db,
        user_id=user.id,
        feature="flashcards",
        title=f"Flashcards: Module {mod.module_number} ({mod.title})",
        prompt_text=f"{len(res['flashcards'])} flashcards from Module {mod.module_number}",
        response_text=res.get("summary", ""),
        response_json=res.get("flashcards", []),
        source=res.get("source", ""),
        ai_used=bool(res.get("ai_used", False)),
        subject_id=mod.subject_id,
        module_id=mod.id,
    )
    return {
        "module_id": module_id,
        **res,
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
