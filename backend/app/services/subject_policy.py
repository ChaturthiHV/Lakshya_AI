"""Subject policy: which subjects a branch does NOT offer, and each subject's study priority.

1. EXCLUDED_SUBJECTS - subjects that must never appear for a given (branch, semester).
   CSE sem 5 has no Unix System Programming (BCS515C) and no Distributed Systems (BCS515D).
   Loaders skip them and `apply_subject_policy` hides any copy that is already in the database.

2. Priority (1 = low, 10 = high) for every subject of every department. It is stored on the
   subject (`subjects.priority`), so the student and admin dashboards both show the same number.
   Rule of thumb used below:
     9-10  core subjects that carry most of the exams and interviews (DSA, DBMS, OS, ADA, CN, DSP ...)
     7-8   other core / IPCC theory and the main electives for the branch
     5-6   labs, general electives, maths-type support subjects
     3-4   management / research / bridging subjects
     1-2   mandatory non-credit and awareness subjects (NSS/Yoga, Environmental, UHV, IKS ...)
   Priority is applied only to subjects whose priority was never edited by an admin, so a number an
   admin typed by hand is never overwritten on restart.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import Branch, EditHistory, Module, NoteResource, Subject, SubjectResource, YouTubeLink

log = logging.getLogger(__name__)

# (branch code, semester, subject code) that must not exist.
EXCLUDED_SUBJECTS: set[tuple[str, int, str]] = {
    ("CSE", 5, "BCS515C"),  # Unix System Programming
    ("CSE", 5, "BCS515D"),  # Distributed Systems
}


def is_excluded(branch_code: str | None, semester: int | None, subject_code: str | None) -> bool:
    if not (branch_code and semester and subject_code):
        return False
    return (branch_code.strip().upper(), int(semester), subject_code.strip().upper()) in EXCLUDED_SUBJECTS


# Explicit priority by subject code (codes are shared across departments, so one number per subject).
SUBJECT_PRIORITY: dict[str, int] = {
    # ---- Semester 3 (CSE / ISE / AIML / CSD) ----
    "BMATS301": 6, "BCS301": 6,          # Mathematics-III
    "BCS302": 7,                          # Digital Design & Computer Organisation
    "BCS303": 9,                          # Operating Systems
    "BCS304": 10,                         # Data Structures & Applications
    "BCSL305": 7,                         # Data Structures Lab
    "BCS306A": 8,                         # OOP with Java
    # ---- Semester 4 ----
    "BCS401": 9,                          # Analysis & Design of Algorithms
    "BCS402": 7, "BAI402": 7,             # Artificial Intelligence (as listed in this app)
    "BCS403": 10,                         # DBMS
    "BCS405A": 6,                         # Discrete Mathematical Structures
    "BBOC407": 2,                         # Biology for Computer Engineers
    "BUHK408": 2,                         # Universal Human Values
    # ---- Semester 5: CSE / ISE / AIML / CSD / CSBS ----
    "BCS501": 8, "BAI501": 8, "BCG501": 8,   # Software Engineering & Project Management
    "BCS502": 9, "BAI502": 9, "BCG502": 9,   # Computer Networks
    "BCS503": 7, "BAI503": 7, "BCG503": 7,   # Theory of Computation
    "BCSL504": 6,                         # Web Technology Lab
    "BAIL504": 6,                         # Data Visualization Lab
    "BCBL504": 6,                         # Computational Statistics Lab
    "BCGL504": 6,                         # OO Design & UML Lab
    "BCS515B": 6,                         # Artificial Intelligence (PEC)
    "BCS515C": 5, "BCS515D": 5,           # Unix System Programming / Distributed Systems (ISE only)
    "BAI515A": 6, "BAI515B": 6, "BAI515E": 6,  # Computer Vision / Information Retrieval / EDA
    "BCB501": 5,                          # Fundamentals of Management (CSBS)
    "BCS586": 5,                          # Mini Project
    "BRMK557": 3,                         # Research Methodology & IPR
    "BCS508": 2, "BESK508": 2,            # Environmental Studies
    "BYOK559": 1,                         # NSS / Physical Education / Yoga
    # ---- Semester 5: ECE ----
    "BEC501": 4,                          # Technological Innovation & Management Entrepreneurship
    "BEC502": 9,                          # Digital Signal Processing
    "BEC503": 9,                          # Digital Communication
    "BECL504": 6,                         # Digital Communication Lab
    "BEC515C": 5,                         # Data Structures using C++
    # ---- Semester 6 ----
    "BCS601": 8,                          # Cloud Computing
    "BCS602": 9, "BAI602": 9, "BIS602": 9, "BCG601": 9,  # Machine Learning
    "BAI601": 8,                          # Natural Language Processing
    "BIS601": 9,                          # Full Stack Development
    "BIS613D": 6,                         # Cloud Computing & Security
    "BCG602": 6,                          # Human-Computer Interaction
    "BCGL606": 6,                         # UI/UX Design Lab
    "BCB601": 7, "BCB602": 5,             # AI for Business / Business Strategy
    "BEC601": 9, "BEC602": 8, "BECL606": 6,  # Embedded Systems / VLSI / VLSI Lab
    "BEIKS609": 2,                        # Indian Knowledge System
    "BCS685": 5, "BAI685": 5, "BIS685": 5,  # Major Project Phase-I
    # ---- Semester 7 ----
    "BCS701": 7,                          # Internet of Things
    "BCS702": 7, "BIS702": 7,             # Parallel Computing
    "BCS703": 8, "BIS703": 8, "BAI703": 7,  # Cryptography / Information / Data Security
    "BAI701": 8, "BAI702": 8,             # Deep Learning & RL / Machine Learning II
    "BIS701": 8,                          # Big Data Analytics
    "BCB701": 7,                          # Business Intelligence & Data Analytics
    "BCG701": 6,                          # Robotic Process Automation
    "BEC701": 8, "BEC702": 8, "BEC703": 7,  # Microwave / Computer Networks & Protocols / Optical & Wireless
    "BME755A": 2,                         # Open elective: Non-Traditional Machining
    "BCS786": 6, "BAI786": 6, "BIS786": 6, "BCB786": 6, "BCG786": 6, "BEC786": 6,  # Major Project Phase-II
    # ---- Semester 8 ----
    "BCS803": 5, "BAI803": 5, "BIS803": 5, "BCB803": 5, "BCG803": 5, "BEC803": 5,  # Internship
}

_NAME_RULES: list[tuple[re.Pattern, int]] = [
    (re.compile(r"yoga|nss|physical education"), 1),
    (re.compile(r"environment|human values|indian knowledge|biology|ethics|constitution"), 2),
    (re.compile(r"research methodology|ipr|management|entrepreneur"), 3),
    (re.compile(r"internship|major project|mini project|project phase"), 5),
    (re.compile(r"data structures|database|dbms|operating system|algorithm"), 9),
    (re.compile(r"network|machine learning|signal processing|communication"), 8),
]


def default_priority(code: str, name: str = "", subject_type: str = "Theory", credits: int | None = None) -> int:
    """Priority for a subject that is not in SUBJECT_PRIORITY (new or admin-imported subjects)."""
    c = (code or "").strip().upper()
    if c in SUBJECT_PRIORITY:
        return SUBJECT_PRIORITY[c]
    n = (name or "").lower()
    for pat, val in _NAME_RULES:
        if pat.search(n):
            return val
    if subject_type == "Non-credit":
        return 1
    if subject_type == "Lab":
        return 6
    if credits is not None and credits >= 4:
        return 7
    return 5


def apply_subject_policy(db: Session) -> dict:
    """Hide excluded subjects and set the priority of every subject. Idempotent, safe on every start."""
    branch_code = {b.id: b.code for b in db.query(Branch).all()}
    edited = {
        rid for (rid,) in db.query(EditHistory.record_id)
        .filter(EditHistory.table_name == "subjects", EditHistory.action == "edit").all()
    }
    hidden = prioritised = 0
    for s in db.query(Subject).filter(Subject.is_deleted == False).all():  # noqa: E712
        if is_excluded(branch_code.get(s.branch_id), s.semester, s.code):
            s.is_deleted, s.deleted_at, s.status = True, datetime.now(timezone.utc), "Hidden"
            hidden += 1
            continue
        if s.id in edited:
            continue  # an admin chose this number; leave it
        want = default_priority(s.code, s.name, s.subject_type, s.credits)
        if s.priority != want:
            s.priority = want
            prioritised += 1
    db.commit()
    if hidden or prioritised:
        log.info("subject_policy: hid %d excluded subject(s), set priority on %d", hidden, prioritised)
    return {"hidden": hidden, "prioritised": prioritised}


# ---- subjects that have no chapters: labs, projects, internships, NSS / PE / Yoga ----
# They are learnt from additional resources (lab manuals, programs, guidelines, formats, links), not from 5 modules.
MODULE_FREE_NAME = re.compile(r"^\s*(mini\s+project|major\s+project|project\s+work|internship|seminar)\b", re.I)


def is_module_free(subject_type: str | None, name: str | None) -> bool:
    """True for labs, non-credit subjects (NSS / PE / Yoga), mini and major projects and internships.
    A theory subject that only has "Project" in its name (Software Engineering and Project Management) is NOT module-free."""
    return (subject_type or "").strip() in ("Lab", "Non-credit") or bool(MODULE_FREE_NAME.search(name or ""))


def apply_module_free_policy(db: Session) -> dict:
    """Remove the chapters of module-free subjects and keep everything they held as additional resources. Idempotent.

    * the subject's modules are hidden (soft delete),
    * a note file that sat in a module becomes an additional resource of the subject (nothing is lost),
    * resources and videos that pointed at a module now belong to the subject."""
    subs = [s for s in db.query(Subject).filter(Subject.is_deleted == False).all() if is_module_free(s.subject_type, s.name)]  # noqa: E712
    removed = moved = 0
    now = datetime.now(timezone.utc)
    for sub in subs:
        mods = db.query(Module).filter(Module.subject_id == sub.id, Module.is_deleted == False).all()  # noqa: E712
        notes = db.query(NoteResource).filter(NoteResource.subject_id == sub.id, NoteResource.is_deleted == False).all()  # noqa: E712
        if not mods and not notes:
            continue
        have = {d for (d,) in db.query(SubjectResource.drive_id).filter(SubjectResource.subject_id == sub.id).all()}
        for n in notes:
            if n.drive_file_id not in have:
                db.add(SubjectResource(subject_id=sub.id, module_id=None, kind="notes", title=n.title, link_type="file",
                                       drive_id=n.drive_file_id, link_healthy=n.link_healthy, status="Published"))
                have.add(n.drive_file_id)
            n.is_deleted, n.deleted_at = True, now
            moved += 1
        ids = [m.id for m in mods]
        if ids:
            db.query(SubjectResource).filter(SubjectResource.module_id.in_(ids)).update({SubjectResource.module_id: None}, synchronize_session=False)
            db.query(YouTubeLink).filter(YouTubeLink.module_id.in_(ids)).update({YouTubeLink.module_id: None}, synchronize_session=False)
        for m in mods:
            m.is_deleted, m.deleted_at = True, now
            removed += 1
    db.commit()
    if removed or moved:
        log.info("subject_policy: removed %d module(s) from labs/projects/NSS-Yoga, kept %d note file(s) as additional resources", removed, moved)
    return {"modules_removed": removed, "notes_kept": moved}
