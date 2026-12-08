"""Student Academic features (S4-S19): subjects, Drive viewer, AI explain/quiz, question bank, bookmarks, reports."""

import asyncio
import os
import re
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
    Branch,
    Module,
    NoteResource,
    QuizAttempt,
    SubjectResource,
    QuestionItem,
    QuestionPaper,
    Scheme,
    Skill,
    StudentProfile,
    StudentReport,
    StudentSubjectState,
    Subject,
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
    project_advisor_chat,
    select_relevant_note_text,
    find_past_questions_online,
    generate_module_flashcards,
    generate_module_quiz,
    grade_short_answer,
)
from ..services.graph_matching import group_question_bank_by_module
from ..services.drive_text import fetch_drive_pdf_text, fetch_google_file_text
from ..services.parsers import build_drive_urls, build_youtube_embed_url
from ..services.subject_policy import is_module_free
from ..services.search import run_search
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


# ---------------------------------------------------------------- question bank availability
NO_QB_LAB = "Lab / project / internship / non-credit subject: no question bank"


def _qb_info(db: Session, sub: Subject, paper_count: int | None = None) -> dict:
    """Labs, projects, internships and NSS/Yoga have no question bank; every other subject does."""
    if is_module_free(sub.subject_type, sub.name):
        return {"question_bank_available": False, "qb_reason": NO_QB_LAB, "paper_count": 0}
    if paper_count is None:
        paper_count = db.query(QuestionPaper).filter(
            QuestionPaper.subject_id == sub.id, QuestionPaper.is_deleted == False, QuestionPaper.status == "Published"  # noqa: E712
        ).count()
    return {"question_bank_available": True, "qb_reason": "", "paper_count": paper_count}


def _project_subject_kind(name: Optional[str], code: Optional[str] = "") -> Optional[str]:
    """Identify whether a subject is a semester Mini Project or Major Project subject."""
    n = (name or "").lower()
    c = (code or "").strip().upper()
    if "mini project" in n or "mini-project" in n or re.search(r"586$", c):
        return "mini"
    if "major project" in n or "major-project" in n or "project phase" in n or "project work" in n or re.search(r"(685|786)$", c):
        return "major"
    return None


# ---------------------------------------------------------------- de-duplication for mock papers
_STOP = {"the", "a", "an", "of", "and", "or", "to", "in", "is", "are", "with", "for", "on", "by", "what", "explain", "write", "briefly", "define"}


def _tokens(text: str) -> frozenset:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return frozenset(w for w in words if w not in _STOP)


def _is_repeat(text: str, seen: list[frozenset], threshold: float = 0.8) -> bool:
    """True when this question is the same as one already used (same wording, or almost the same)."""
    t = _tokens(text)
    if not t:
        return False
    for o in seen:
        if t == o:
            return True
        inter = len(t & o)
        if inter and inter / len(t | o) >= threshold:
            return True
    return False


# ---------------------------------------------------------------- question paper files (QP / MQP PDFs)
QP_TITLE = re.compile(r"\b(m?qp|question\s*papers?|model\s*question)\b", re.I)
_QP_TEXT_CACHE: dict[str, str] = {}
_MARK_RE = re.compile(r"(\d{1,2})\s*(?:marks?|m)\b", re.I)
_PART_RE = re.compile(r"^\s*(?:Q\.?\s*0*(\d{1,2})\s*[\.\):-]?\s*)?([a-e])\s*[\.\)]\s+(.*)$", re.I)
_QNUM_RE = re.compile(r"^\s*Q\.?\s*0*(\d{1,2})\b\s*[\.\):-]?\s*(.*)$", re.I)
_MOD_RE = re.compile(r"^\s*module\s*[-:–]?\s*(\d)\b", re.I)


def is_qp_resource(rsc: SubjectResource) -> bool:
    """A question paper file: kind question_paper, or a title that says QP / MQP / question paper."""
    return rsc.kind == "question_paper" or (rsc.kind not in ("question_bank", "notes", "lab") and bool(QP_TITLE.search(rsc.title or "")))


def parse_qp_text(text: str, label: str, n_modules: int = 5) -> list[dict]:
    """Split the text of a VTU-style question paper into questions: module, marks and wording."""
    items: list[dict] = []
    cur_mod, cur_q, buf = None, 0, None

    def flush():
        nonlocal buf
        if buf:
            body = re.sub(r"\s+", " ", buf["text"]).strip()
            m = _MARK_RE.findall(body)
            marks = int(m[-1]) if m else 8
            body = _MARK_RE.sub("", body).strip(" .-–—|")
            mod = buf["module"] or (min(n_modules, max(1, (buf["q"] + 1) // 2)) if buf["q"] else 1)
            if 25 <= len(body) <= 500 and marks <= 25:
                items.append({"module_number": mod, "q_number": str(buf["q"] or ""), "part": buf["part"], "text": body,
                              "marks": marks, "topic": "", "exam_label": label})
        buf = None

    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.strip(" .-–").upper() == "OR":
            flush()
            continue
        mm = _MOD_RE.match(line)
        if mm:
            flush()
            cur_mod = min(n_modules, int(mm.group(1)))
            continue
        pm = _PART_RE.match(line)
        qm = _QNUM_RE.match(line)
        if pm:
            flush()
            if pm.group(1):
                cur_q = int(pm.group(1))
            buf = {"text": pm.group(3), "part": pm.group(2).lower(), "q": cur_q, "module": cur_mod}
        elif qm and qm.group(2):
            flush()
            cur_q = int(qm.group(1))
            buf = {"text": qm.group(2), "part": "", "q": cur_q, "module": cur_mod}
        elif buf:
            if re.match(r"^(page|usn|time|max|note|\d+\s*of\s*\d+)", line, re.I):
                continue
            buf["text"] += " " + line
    flush()
    return items


def _qp_sources(db: Session, sub: Subject) -> list[tuple[str, str, str]]:
    """(label, drive id, link type) of every question paper file of this subject."""
    out: list[tuple[str, str, str]] = []
    for p in db.query(QuestionPaper).filter(QuestionPaper.subject_id == sub.id, QuestionPaper.is_deleted == False, QuestionPaper.status == "Published").all():  # noqa: E712
        if p.drive_file_id:
            out.append((f"{p.exam_month} {p.exam_year}".strip() or p.title, p.drive_file_id, "file"))
    for r in db.query(SubjectResource).filter(SubjectResource.subject_id == sub.id, SubjectResource.is_deleted == False, SubjectResource.status == "Published").all():  # noqa: E712
        if is_qp_resource(r) and r.drive_id and r.link_type in ("file", "gdoc", "gslides"):
            out.append((r.title, r.drive_id, r.link_type))
    return out


def _load_qp_text(src: tuple[str, str, str]) -> tuple[tuple[str, str, str], str]:
    label, fid, ltype = src
    key = f"{ltype}:{fid}"
    if key not in _QP_TEXT_CACHE:
        _QP_TEXT_CACHE[key] = fetch_drive_pdf_text(fid, timeout=8.0) if ltype == "file" else fetch_google_file_text(fid, ltype, timeout=8.0)
    return src, _QP_TEXT_CACHE[key]


def _read_qp_questions(sources: list[tuple[str, str, str]], n_modules: int) -> list[dict]:
    """Scan every question paper file at the same time; a file that was scanned before comes from memory."""
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=min(8, len(sources))) as pool:
        loaded = list(pool.map(_load_qp_text, sources))
    rows: list[dict] = []
    for (label, fid, _ltype), text in loaded:
        for i, q in enumerate(parse_qp_text(text, label, n_modules)):
            rows.append({**q, "id": f"qp-{fid[:8]}-{i}"})
    return rows


async def _qp_file_questions(db: Session, sub: Subject, n_modules: int) -> list[dict]:
    """Questions read from the text of all question paper files (PDF, Google Doc), without blocking the server."""
    sources = _qp_sources(db, sub)
    if not sources:
        return []
    return await asyncio.to_thread(_read_qp_questions, sources, n_modules)


class ModuleToggleReq(BaseModel):
    module_id: int
    completed: bool


class ExplainReq(BaseModel):
    module_id: int
    topic: str = Field(min_length=1, max_length=200)
    refresh: bool = False


class ExplainResourceReq(BaseModel):
    subject_id: int
    resource_id: Optional[int] = None  # one additional resource; leave empty to explain the whole subject (labs, projects, NSS/Yoga)
    topic: Optional[str] = Field(None, max_length=200)
    refresh: bool = False


class QuizSubmitReq(BaseModel):
    module_id: int
    answers: dict[str, str]  # question_id -> student answer
    attempt_id: Optional[int] = None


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
        ) if not is_module_free(sub.subject_type, sub.name) else []
        st = states.get(sub.id)
        done_ids = set(st.completed_module_ids if st else [])
        exam = next_date_for_subject(my_events, sub.code, today_ist())
        weak_topics = st.weak_topics if st else []
        quiz_acc = st.quiz_accuracy if st else None

        out.append({
            "id": sub.id,
            "code": sub.code,
            "name": sub.name,
            "semester": sub.semester,
            "credits": sub.credits,
            "description": sub.description,
            "subject_type": sub.subject_type,
            "is_elective": sub.is_elective,
            "exam_date": exam,
            "priority": sub.priority,
            "weak_topics": weak_topics,
            "quiz_accuracy": quiz_acc,
            "completed_module_ids": list(done_ids),
            "module_free": is_module_free(sub.subject_type, sub.name),
            "is_project_subject": bool(_project_subject_kind(sub.name, sub.code)),
            "project_kind": _project_subject_kind(sub.name, sub.code),
            "connected_project": st.selected_project if st else None,
            **_qb_info(db, sub),
            "modules_total": len(mods),
            "modules_done": len([m for m in mods if m.id in done_ids]),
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
    module_free = is_module_free(sub.subject_type, sub.name)
    if module_free:
        mods = []  # labs, projects, internships and NSS/Yoga: additional resources only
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
    if module_free:
        q_items, papers = [], []  # labs etc.: no question bank, no question papers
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

    is_proj = bool(_project_subject_kind(sub.name, sub.code))
    chat_rows = (
        db.query(AIInteractionHistory)
        .filter(
            AIInteractionHistory.user_id == user.id,
            AIInteractionHistory.subject_id == subject_id,
            AIInteractionHistory.feature == "project_chat",
        )
        .order_by(AIInteractionHistory.created_at.asc(), AIInteractionHistory.id.asc())
        .limit(60)
        .all()
        if is_proj
        else []
    )

    return {
        "id": sub.id,
        "code": sub.code,
        "name": sub.name,
        "semester": sub.semester,
        "credits": sub.credits,
        "description": sub.description,
        "subject_type": sub.subject_type,
        "module_free": module_free,
        "is_project_subject": is_proj,
        "project_kind": _project_subject_kind(sub.name, sub.code),
        "connected_project": st.selected_project if st else None,
        "project_chat": [
            {
                "id": r.id,
                "question": r.prompt_text,
                "answer": r.response_text,
                "ai_used": r.ai_used,
                "label": AI_LABEL,
                "created_at": r.created_at.isoformat(),
            }
            for r in chat_rows
        ],
        **_qb_info(db, sub, paper_count=len(papers)),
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


_KIND_WORDS = {
    "notes": "notes", "lab": "lab manual / lab programs", "question_bank": "question bank", "question_paper": "question paper",
    "textbook": "textbook", "syllabus": "syllabus", "resource_folder": "resource folder", "youtube_search": "video search",
}


def _default_subject_topic(sub: Subject) -> str:
    n = (sub.name or "").strip()
    if sub.subject_type == "Lab":
        return f"{n}: aim, the key concepts and the programs or experiments, explained one by one"
    if sub.subject_type == "Non-credit":
        return f"{n}: what it involves, what you have to do and what to know"
    return f"{n}: how to plan it, what to deliver, the report and the viva"


def _resource_text(rsc: SubjectResource) -> str:
    """Text of one additional resource when it is a readable public file. Folders and video searches have none."""
    if os.getenv("PYTEST_CURRENT_TEST") or not rsc.drive_id or rsc.link_type in ("folder", "ytsearch"):
        return ""
    from ..services.drive_text import fetch_drive_pdf_text, fetch_google_file_text

    if rsc.link_type in ("gdoc", "gslides"):
        return fetch_google_file_text(rsc.drive_id, rsc.link_type)
    return fetch_drive_pdf_text(rsc.drive_id)


@router.post("/ai/explain-resource")
@limiter.limit("30/minute")
async def ai_explain_resource(
    request: Request,
    req: ExplainResourceReq = Body(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explain an additional resource (a lab manual, a question bank, a project guideline ...), or the whole subject when it
    has no chapters. Same teaching format as the chapter explanation."""
    prof = _get_profile(db, user)
    sub = db.query(Subject).filter(Subject.id == req.subject_id, Subject.is_deleted == False, Subject.status == "Published").first()  # noqa: E712
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")
    live = (SubjectResource.subject_id == sub.id, SubjectResource.is_deleted == False, SubjectResource.status == "Published")  # noqa: E712
    rsc = None
    if req.resource_id:
        rsc = db.query(SubjectResource).filter(SubjectResource.id == req.resource_id, *live).first()
        if not rsc:
            raise HTTPException(status_code=404, detail="Resource not found")

    head = [f"Subject: {sub.code} {sub.name} ({sub.subject_type}, {sub.credits} credits)."]
    if (sub.description or "").strip():
        head.append(sub.description.strip())
    mod = db.get(Module, rsc.module_id) if rsc and rsc.module_id else None
    if rsc:
        head.append(f"Resource: \"{rsc.title}\" ({_KIND_WORDS.get(rsc.kind, rsc.kind)}).")
        if mod and not mod.is_deleted:
            tp = [str(t) for t in (mod.topics or []) if str(t).strip()]
            head.append(f"It belongs to Module {mod.module_number}: {mod.title}." + (f" Topics: {', '.join(tp)}." if tp else ""))
        body = _resource_text(rsc)
        if not body and rsc.link_type == "folder":
            head.append("This is a Drive folder of files; teach the topic from the subject and the folder title.")
    else:
        others = db.query(SubjectResource).filter(*live).order_by(SubjectResource.kind, SubjectResource.id).all()
        if others:
            head.append("Resources of this subject: " + "; ".join(f"{r.title} ({_KIND_WORDS.get(r.kind, r.kind)})" for r in others[:12]) + ".")
        order = {"lab": 0, "notes": 1, "textbook": 2, "syllabus": 3}
        readable = sorted([r for r in others if r.kind in order], key=lambda r: order[r.kind])
        parts: list[str] = []
        for r in readable[:2]:  # a click must stay fast
            t = _resource_text(r)
            if t:
                parts.append(t[:3000])
        body = "\n\n".join(parts)
    text = "\n".join(head) + ("\n\n" + body[:6000] if body else "")

    topic = (req.topic or "").strip() or (rsc.title if rsc else _default_subject_topic(sub))
    scope = f"Resource: {rsc.title[:80]}" if rsc else f"{sub.name} resources"
    res = await explain_module_concept(
        db, user.pseudonym_id, prof.ai_enabled, mod.module_number if mod else 0, topic, text, refresh=req.refresh, scope_label=scope,
    )
    _log_ai_history(
        db,
        user_id=user.id,
        feature="explain",
        title=f"Explain: {topic[:120]} ({scope})",
        prompt_text=topic,
        response_text=res.get("explanation", ""),
        response_json=res.get("sections"),
        source=res.get("source", ""),
        ai_used=bool(res.get("ai_used", False)),
        subject_id=sub.id,
        module_id=mod.id if mod else None,
    )
    return {**res, "topic": topic, "resource": {"id": rsc.id, "title": rsc.title, "kind": rsc.kind} if rsc else None}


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


def _bank_for_subject(db: Session, subject_id: int, extra: list[dict] | None = None) -> tuple[list[dict], list]:
    """Past-paper questions stored for this subject, grouped by module with repeat counts."""
    mods = db.query(Module).filter(Module.subject_id == subject_id, Module.is_deleted == False, Module.status == "Published").order_by(Module.module_number).all()  # noqa: E712
    mod_num = {m.id: m.module_number for m in mods}
    papers = {p.id: f"{p.exam_month} {p.exam_year}" for p in db.query(QuestionPaper).filter(QuestionPaper.subject_id == subject_id, QuestionPaper.is_deleted == False).all()}  # noqa: E712
    items = db.query(QuestionItem).filter(QuestionItem.subject_id == subject_id, QuestionItem.is_deleted == False, QuestionItem.status == "Published").all()  # noqa: E712
    grouped = group_question_bank_by_module([
        {"id": q.id, "module_number": mod_num.get(q.module_id, 1), "q_number": q.q_number, "part": q.part, "text": q.text,
         "marks": q.marks, "topic": q.topic, "exam_label": papers.get(q.paper_id, "")}
        for q in items
    ] + list(extra or []))
    return grouped, mods


def _group_web_questions(rows: list[dict]) -> list[dict]:
    return group_question_bank_by_module([
        {"id": f"web-{i}", "module_number": r["module_number"], "q_number": "", "part": "", "text": r["text"],
         "marks": r["marks"], "topic": r["topic"], "exam_label": r.get("exam", "")}
        for i, r in enumerate(rows)
    ])


def _weighted_order(pool: list[dict]) -> list[dict]:
    """Random order that still favours the most repeated questions, so every Regenerate gives a different paper."""
    import random

    return sorted(pool, key=lambda q: random.random() ** (1.0 / max(1, int(q.get("repeat_count") or 1))), reverse=True)


def _pick_choice(pool: list[dict], seen: list[frozenset], target: int = 20) -> list[dict]:
    """Take the most-repeated questions until the choice is worth about `target` marks.
    A question already used anywhere in this paper (or a near copy) is skipped, so nothing appears twice."""
    chosen, total = [], 0
    while pool and total < target and len(chosen) < 4:
        q = pool.pop(0)
        if _is_repeat(q.get("text", ""), seen):
            continue
        seen.append(_tokens(q.get("text", "")))
        chosen.append(q)
        total += int(q.get("marks") or 10)
    return chosen


async def _bank_with_web_fallback(db: Session, user: User, sub: Subject, refresh: bool = False, extra: list[dict] | None = None) -> dict:
    """Stored past-paper questions first; if there are too few, search the web by subject code."""
    prof = _get_profile(db, user)
    grouped, mods = _bank_for_subject(db, sub.id, extra)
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
    if is_module_free(sub.subject_type, sub.name):
        return {"subject": sub.name, "code": sub.code, "sections": [], "source": "none", "note": NO_QB_LAB + ", so no mock paper can be made.",
                "fallback_reason": "", "history_id": None}
    seen: list[frozenset] = []  # every question used so far in this paper
    n_mods = db.query(Module).filter(Module.subject_id == sub.id, Module.is_deleted == False, Module.status == "Published").count() or 5  # noqa: E712
    file_qs = await _qp_file_questions(db, sub, n_mods)  # questions read from every QP / MQP file
    if mode == "ai":
        grouped, mods = _bank_for_subject(db, sub.id, file_qs)
        bank = {"modules": grouped, "mods": mods, "source": "past_papers", "stored": 0, "web": 0}
    else:
        grouped, mods = _bank_for_subject(db, sub.id, file_qs)
        bank = {"modules": grouped, "mods": mods, "source": "past_papers", "stored": sum(g["total_questions"] for g in grouped), "web": 0}
    title_of = {m.module_number: m.title for m in bank["mods"]}
    mod_numbers = sorted(title_of)[:5] or [1, 2, 3, 4, 5]

    def _part(q: dict) -> dict:
        return {"text": q["text"], "marks": q["marks"], "topic": q.get("topic", ""), "repeat_count": q.get("repeat_count", 1),
                "years": [y for y in q.get("years", []) if y], "ai_generated": False}

    def _build_real() -> dict[int, list[dict]]:
        out: dict[int, list[dict]] = {}
        for g in sorted(bank["modules"], key=lambda x: x["module_number"]):
            pool = _weighted_order([dict(q) for q in g["questions"]])
            choices = [c for c in (_pick_choice(pool, seen), _pick_choice(pool, seen)) if c]
            if choices:
                out[g["module_number"]] = [{"parts": [_part(q) for q in c]} for c in choices]
        return out

    real: dict[int, list[dict]] = {} if mode == "ai" else _build_real()

    missing = [] if (real and mode != "ai") else [n for n in mod_numbers if n not in real]  # AI only when nothing real was found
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
            kept = []
            for c in choices:
                parts = []
                for p in c["parts"]:
                    if _is_repeat(p.get("text", ""), seen):
                        continue
                    seen.append(_tokens(p.get("text", "")))
                    parts.append({**p, "repeat_count": 0, "years": [], "ai_generated": True})
                if parts:
                    kept.append({"parts": parts})
            if kept:
                ai_modules[n] = kept
        if mode == "ai" and not ai_modules:  # AI unavailable: fall back to the real questions from the papers
            seen.clear()
            real = _build_real()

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
        msg = "The question paper could not be prepared right now. Please try again." + (f" ({ai_reason})" if ai_reason else "")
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
    paper = {
        "subject": sub.name, "code": sub.code, "format": "Answer any ONE full question from each module",
        "total_marks": sum(max(c["marks"] for c in s["choices"]) for s in sections),
        "sections": sections, "source": source, "note": notes.get(source, ""), "fallback_reason": ai_reason,
        "no_repeats": True,
    }
    n_papers = len(_qp_sources(db, sub))
    paper["analysed_papers"] = n_papers
    stamp = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M")
    row = _log_ai_history(
        db, user.id, "mock_paper", f"Mock paper · {sub.code} · {stamp} UTC",
        f"Mock paper for {sub.code} (mode={mode})", f"{paper['total_marks']} marks · {source}",
        response_json=paper, source=source, ai_used=bool(n_ai), subject_id=sub.id,
    )
    paper["history_id"] = row.id
    paper["title"] = row.title
    return paper


def _paper_row(r: AIInteractionHistory, full: bool = False) -> dict:
    pj = r.response_json or {}
    out = {
        "id": r.id, "title": r.title, "created_at": r.created_at.isoformat() if r.created_at else "",
        "total_marks": pj.get("total_marks", 0), "source": pj.get("source", ""),
        "modules": len(pj.get("sections", [])),
    }
    if full:
        out["paper"] = {**pj, "history_id": r.id, "title": r.title}
    return out


@router.get("/ai/mock-papers/{subject_id}")
def list_mock_papers(subject_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """History of every mock paper this student generated for the subject (newest first)."""
    rows = (
        db.query(AIInteractionHistory)
        .filter(AIInteractionHistory.user_id == user.id, AIInteractionHistory.feature == "mock_paper", AIInteractionHistory.subject_id == subject_id)
        .order_by(AIInteractionHistory.created_at.desc())
        .limit(100)
        .all()
    )
    return [_paper_row(r) for r in rows]


@router.get("/ai/mock-papers/item/{history_id}")
def get_mock_paper(history_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(AIInteractionHistory, history_id)
    if not r or r.user_id != user.id or r.feature != "mock_paper":
        raise HTTPException(status_code=404, detail="Mock paper not found")
    return _paper_row(r, full=True)["paper"]


@router.delete("/ai/mock-papers/item/{history_id}")
def delete_mock_paper(history_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(AIInteractionHistory, history_id)
    if not r or r.user_id != user.id or r.feature != "mock_paper":
        raise HTTPException(status_code=404, detail="Mock paper not found")
    db.delete(r)
    db.commit()
    return {"deleted": True}


@router.get("/ai/scan-papers/{subject_id}")
async def scan_question_papers(subject_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Reads all question papers of the subject ahead of time so Generate Mock Paper is instant."""
    sub = db.get(Subject, subject_id)
    if not sub or is_module_free(sub.subject_type, sub.name):
        return {"papers": 0, "questions": 0}
    n_mods = db.query(Module).filter(Module.subject_id == sub.id, Module.is_deleted == False, Module.status == "Published").count() or 5  # noqa: E712
    qs = await _qp_file_questions(db, sub, n_mods)
    return {"papers": len(_qp_sources(db, sub)), "questions": len(qs)}


@router.get("/ai/find-past-questions/{subject_id}")
async def find_past_questions(subject_id: int, refresh: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Question bank lookup: stored past questions, plus an online search by subject code when there are too few."""
    sub = db.get(Subject, subject_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")
    if is_module_free(sub.subject_type, sub.name):
        return {"source": "none", "web_count": 0, "question_bank": []}
    n_mods = db.query(Module).filter(Module.subject_id == sub.id, Module.is_deleted == False, Module.status == "Published").count() or 5  # noqa: E712
    bank = await _bank_with_web_fallback(db, user, sub, refresh, await _qp_file_questions(db, sub, n_mods))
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
def search_academic(q: str = "", type: str = "all", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """S17: Ranked search / browse across subjects, modules, skills, companies and more."""
    return run_search(db, _get_profile(db, user), q[:100], type)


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


# ---------------------------------------------------------------- Connect Projects to Mini / Major Project Subjects


class ConnectProjectReq(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    description: str = ""
    problem_statement: str = ""
    provider: str = ""
    url: str = ""
    skills: list[str] = Field(default_factory=list)
    level: str = ""
    duration: str = ""
    hours: float = 0.0
    milestones: list[str] = Field(default_factory=list)
    custom: bool = False


class ConnectSemesterProjectReq(ConnectProjectReq):
    subject_id: Optional[int] = None
    project_kind: Optional[str] = None  # mini | major


def _semester_project_subjects(db: Session, prof: StudentProfile) -> list[Subject]:
    q = db.query(Subject).filter(Subject.is_deleted == False, Subject.status == "Published")  # noqa: E712
    if prof.scheme_id:
        q = q.filter(Subject.scheme_id == prof.scheme_id)
    if prof.branch_id:
        q = q.filter(Subject.branch_id == prof.branch_id)
    if prof.semester:
        q = q.filter(Subject.semester == prof.semester)
    subs = q.order_by(Subject.code).all()
    electives = set(prof.elective_subject_ids or [])
    return [
        s for s in subs
        if (not s.is_elective or s.id in electives) and _project_subject_kind(s.name, s.code) is not None
    ]


def _default_project_meta_for_sem(db: Session, prof: StudentProfile, kind_hint: Optional[str] = None) -> Optional[dict]:
    sem = int(prof.semester or 4)
    if kind_hint == "mini" or (kind_hint is None and sem == 5):
        return {
            "kind": "mini",
            "name": "Mini Project",
            "code_suffix": "586",
            "credits": 2,
            "semester": sem,
            "description": "Team software mini-project: problem definition, SRS, design, implementation & demo.",
        }
    if kind_hint == "major" or (kind_hint is None and sem in (6, 7, 8)):
        phase = "Major Project Phase-I" if sem == 6 else "Major Project Phase-II"
        return {
            "kind": "major",
            "name": phase,
            "code_suffix": "685" if sem == 6 else "786",
            "credits": 2 if sem == 6 else 6,
            "semester": sem,
            "description": "Problem identification, architecture/synopsis, full implementation, testing & viva-voce." if sem == 6 else "Full implementation, testing, experimental results, report & final viva-voce.",
        }
    return None


def _clear_project_chat(db: Session, user_id: int, subject_id: int) -> int:
    return (
        db.query(AIInteractionHistory)
        .filter(
            AIInteractionHistory.user_id == user_id,
            AIInteractionHistory.subject_id == subject_id,
            AIInteractionHistory.feature == "project_chat",
        )
        .delete(synchronize_session=False)
    )


def _save_project_on_subject(db: Session, user_id: int, sub: Subject, req: ConnectProjectReq) -> dict:
    st = db.query(StudentSubjectState).filter(
        StudentSubjectState.user_id == user_id, StudentSubjectState.subject_id == sub.id
    ).first()
    if not st:
        st = StudentSubjectState(user_id=user_id, subject_id=sub.id, completed_module_ids=[])
        db.add(st)
    # A project chosen from the Projects catalog is fixed: it can only be replaced by choosing another one
    # from Projects, or by disconnecting it first and then writing your own. Editing it in place is refused.
    cur = st.selected_project or {}
    if req.custom and cur.get("title") and not cur.get("custom"):
        raise HTTPException(
            status_code=409,
            detail="This project was chosen from Projects and cannot be edited. Disconnect it first to add your own project.",
        )
    kind = _project_subject_kind(sub.name, sub.code) or ("mini" if int(sub.semester or 5) <= 5 else "major")
    default_milestones = (
        ["Problem statement & literature/requirements", "System architecture & schema design", "Core implementation", "Testing, report & demo"]
        if kind == "mini"
        else ["Problem identification & literature survey", "System architecture & synopsis", "Full implementation & integration", "Evaluation, IEEE/project report & final viva"]
    )
    project_payload = {
        "title": req.title.strip()[:240],
        "description": req.description.strip(),
        "problem_statement": req.problem_statement.strip(),
        "provider": req.provider.strip() or ("Custom Idea" if req.custom else ""),
        "url": req.url.strip(),
        "skills": [str(s).strip() for s in (req.skills or []) if str(s).strip()][:15],
        "level": req.level.strip(),
        "duration": req.duration.strip(),
        "hours": float(req.hours or 0.0),
        "custom": bool(req.custom),
        "milestones": [str(m).strip() for m in (req.milestones or []) if str(m).strip()] or default_milestones,
        "connected_at": datetime.now(timezone.utc).isoformat(),
    }
    prev = dict(st.selected_project or {})
    if prev.get("title") and prev.get("title") != project_payload["title"]:
        _clear_project_chat(db, user_id, sub.id)  # each project gets its own fresh AI guide chat
    st.selected_project = project_payload
    db.commit()
    return {
        "connected": True,
        "subject_id": sub.id,
        "subject_code": sub.code,
        "subject_name": sub.name,
        "semester": sub.semester,
        "project_kind": kind,
        "connected_project": project_payload,
    }


@router.get("/project-subjects")
def list_semester_project_subjects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return Mini Project / Major Project subject(s) for the student's current semester, plus any already-connected project."""
    prof = _get_profile(db, user)
    subs = _semester_project_subjects(db, prof)
    states = {
        st.subject_id: st
        for st in db.query(StudentSubjectState).filter(StudentSubjectState.user_id == user.id).all()
    }
    rows = [
        {
            "id": s.id,
            "code": s.code,
            "name": s.name,
            "semester": s.semester,
            "project_kind": _project_subject_kind(s.name, s.code),
            "connected_project": states[s.id].selected_project if s.id in states else None,
        }
        for s in subs
    ]
    suggested = None if rows else _default_project_meta_for_sem(db, prof)
    return {"semester": prof.semester, "subjects": rows, "suggested": suggested}


@router.post("/subjects/{subject_id}/connect-project")
def connect_project_to_subject(
    subject_id: int,
    req: ConnectProjectReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = db.query(Subject).filter(Subject.id == subject_id, Subject.is_deleted == False, Subject.status == "Published").first()  # noqa: E712
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")
    return _save_project_on_subject(db, user.id, sub, req)


@router.post("/project-subjects/connect")
def connect_project_for_semester(
    req: ConnectSemesterProjectReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Connect a chosen project to the student's current semester Mini Project or Major Project subject."""
    prof = _get_profile(db, user)
    sub = None
    if req.subject_id:
        sub = db.query(Subject).filter(Subject.id == req.subject_id, Subject.is_deleted == False, Subject.status == "Published").first()  # noqa: E712
    if not sub:
        subs = _semester_project_subjects(db, prof)
        if req.project_kind:
            sub = next((s for s in subs if _project_subject_kind(s.name, s.code) == req.project_kind), None)
        if not sub and subs:
            sub = subs[0]
    if not sub:
        meta = _default_project_meta_for_sem(db, prof, req.project_kind)
        if not meta:
            raise HTTPException(
                status_code=400,
                detail=f"Semester {prof.semester} has no Mini Project or Major Project subject yet.",
            )
        from ..models import Branch, Scheme
        scheme_id = prof.scheme_id or (db.query(Scheme).filter(Scheme.is_deleted == False).first().id)  # noqa: E712
        branch = db.get(Branch, prof.branch_id) if prof.branch_id else db.query(Branch).filter(Branch.scheme_id == scheme_id).first()
        prefix = f"B{(branch.code if branch else 'CS')[:2]}"
        sub = Subject(
            scheme_id=scheme_id,
            branch_id=branch.id if branch else prof.branch_id,
            semester=prof.semester,
            code=f"{prefix}{meta['code_suffix']}",
            name=meta["name"],
            credits=meta["credits"],
            description=meta["description"],
            subject_type="Theory",
            is_elective=False,
            priority=5,
            status="Published",
        )
        db.add(sub)
        db.flush()
    return _save_project_on_subject(db, user.id, sub, req)


@router.delete("/subjects/{subject_id}/connect-project")
def disconnect_project_from_subject(
    subject_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    st = db.query(StudentSubjectState).filter(
        StudentSubjectState.user_id == user.id, StudentSubjectState.subject_id == subject_id
    ).first()
    if st:
        st.selected_project = None
        _clear_project_chat(db, user.id, subject_id)
        db.commit()
    return {"disconnected": True}


class ProjectChatReq(BaseModel):
    message: str = Field(min_length=2, max_length=1000)
    title: Optional[str] = None
    description: Optional[str] = None
    problem_statement: Optional[str] = None
    skills: Optional[list[str]] = None


def _project_chat_rows(db: Session, user_id: int, subject_id: int) -> list[dict]:
    rows = (
        db.query(AIInteractionHistory)
        .filter(
            AIInteractionHistory.user_id == user_id,
            AIInteractionHistory.subject_id == subject_id,
            AIInteractionHistory.feature == "project_chat",
        )
        .order_by(AIInteractionHistory.created_at.asc(), AIInteractionHistory.id.asc())
        .limit(80)
        .all()
    )
    return [
        {
            "id": r.id,
            "question": r.prompt_text,
            "answer": r.response_text,
            "ai_used": r.ai_used,
            "label": AI_LABEL,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/subjects/{subject_id}/project-chat")
def get_project_chat_history(
    subject_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = db.query(Subject).filter(Subject.id == subject_id, Subject.is_deleted == False).first()  # noqa: E712
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")
    return {"subject_id": subject_id, "history": _project_chat_rows(db, user.id, subject_id)}


@router.post("/subjects/{subject_id}/project-chat")
@limiter.limit("30/minute")
async def ask_project_advisor_chat(
    request: Request,
    subject_id: int,
    req: ProjectChatReq = Body(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The single AI Project Guide for a Mini or Major Project: content guidance and ideas only, with saved history."""
    prof = _get_profile(db, user)
    sub = db.query(Subject).filter(Subject.id == subject_id, Subject.is_deleted == False, Subject.status == "Published").first()  # noqa: E712
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")

    st = db.query(StudentSubjectState).filter(
        StudentSubjectState.user_id == user.id, StudentSubjectState.subject_id == subject_id
    ).first()
    saved = dict(st.selected_project or {}) if st else {}
    if not saved.get("title"):
        raise HTTPException(status_code=400, detail="Choose a project from Projects or add your own project first, then ask the AI Project Guide.")
    project_ctx = {
        "title": saved.get("title") or "",
        "description": saved.get("description") or "",
        "problem_statement": saved.get("problem_statement") or "",
        "skills": saved.get("skills") or [],
        "milestones": saved.get("milestones") or [],
    }
    branch = db.get(Branch, prof.branch_id) if prof.branch_id else None
    history = _project_chat_rows(db, user.id, subject_id)

    res = await project_advisor_chat(
        ai_enabled=prof.ai_enabled,
        pseudonym_id=user.pseudonym_id,
        subject_name=f"{sub.code} {sub.name}",
        semester=prof.semester,
        branch_name=branch.name if branch else "Engineering",
        project=project_ctx,
        question=req.message.strip(),
        chat_history=history,
    )
    row = _log_ai_history(
        db,
        user_id=user.id,
        feature="project_chat",
        title=f"{project_ctx['title'] or sub.name}: {req.message.strip()[:120]}",
        prompt_text=req.message.strip(),
        response_text=res["answer"],
        source=res.get("model_used") or "AI Project Guide",
        ai_used=bool(res.get("ai_used", False)),
        subject_id=sub.id,
    )
    entry = {
        "id": row.id,
        "question": row.prompt_text,
        "answer": row.response_text,
        "ai_used": row.ai_used,
        "label": AI_LABEL,
        "created_at": row.created_at.isoformat(),
    }
    return {
        "entry": entry,
        "history": [*history, entry],
        "label": res.get("label", AI_LABEL),
        "fallback_reason": res.get("fallback_reason", ""),
    }


@router.delete("/subjects/{subject_id}/project-chat")
def clear_project_chat_history(
    subject_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = _clear_project_chat(db, user.id, subject_id)
    db.commit()
    return {"cleared": n}
