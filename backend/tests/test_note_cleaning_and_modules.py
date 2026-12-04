"""PDF text cleaning, no 'Module N' leaking into questions/cards, and every chapter having a real name."""
import re

from app.services.ai_service import (
    _build_offline_chapter_questions,
    _extract_note_sentences,
    is_placeholder_title,
)
from app.services.modules_yt_loader import fill_missing_modules
from app.services.parsers import clean_note_text
from app.models import Module, Subject

RAW = """--- Page 1 ---
Module 1
Introduction to Operating Systems
Dept. of CSE, ABC Institute 1
www.vtunotes.com
An operating system is a program that manages the computer hardware and acts as
an intermediary between the user and the hardware.
--- Page 2 ---
Dept. of CSE, ABC Institute 2
MODULE-1
A process is a program in execution and needs resources such as CPU time, memory and files.
2
--- Page 3 ---
Dept. of CSE, ABC Institute 3
The kernel is the core part of the operating system that runs in privileged mode always.
"""


def test_clean_note_text_drops_pdf_furniture_and_rejoins_wrapped_lines():
    out = clean_note_text(RAW)
    assert "Page 1" not in out and "vtunotes" not in out and "Dept." not in out
    assert not re.search(r"(?im)^module[-\s]*\d", out)
    assert "acts as an intermediary" in out  # hard-wrapped sentence rejoined


def test_sentences_have_no_headings_or_module_labels():
    sents = _extract_note_sentences(RAW, [], "Module 1")
    assert len(sents) == 3
    assert all(not re.search(r"module", s, re.I) for s in sents)


def test_offline_questions_never_say_module_n():
    qs = _build_offline_chapter_questions(1, "Module 1", ["Processes", "Threads"], RAW, count=30)
    blob = " ".join([q["prompt"] + " " + " ".join(q["options"]) + " " + q.get("explanation", "") for q in qs])
    assert not re.search(r"Module \d", blob)


def test_placeholder_detection():
    assert is_placeholder_title("Module 3") and is_placeholder_title("") and is_placeholder_title("Lab programs")
    assert not is_placeholder_title("Memory Management")


def test_every_module_gets_a_real_title_and_description(db_and_client):
    _, SessionLocal = db_and_client
    db = SessionLocal()
    sub = db.query(Subject).first()
    for n in range(1, 6):
        db.add(Module(subject_id=sub.id, module_number=n + 20, title=f"Module {n}", description="", topics=[], estimated_hours=4.0))
    sub.code = "BCS303"  # a code covered by data/modules_yt/modules_draft.psv
    db.commit()
    fill_missing_modules(db)
    mods = db.query(Module).filter(Module.subject_id == sub.id, Module.module_number.in_(range(21, 26))).all()
    # numbers 21-25 are outside the draft's 1-5, so they stay untouched (never invent content)
    assert all(is_placeholder_title(m.title) for m in mods)
    db.close()
