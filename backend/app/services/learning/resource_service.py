"""Curated links (features 39-43). Level matching is a named assumption:
a student at level L sees content at levels max(1, L) to min(4, L + 1)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.contracts.learning_contract import LinkDTO
from app.contracts.profile_contract import level_index
from app.models.learning.link import Link, VtuLink


def level_window(student_level: int) -> tuple[int, int]:
    return max(1, student_level), min(4, student_level + 1)


def in_window(content_level: str, student_level: int) -> bool:
    lo, hi = level_window(student_level)
    return lo <= level_index(content_level) <= hi


def list_links(db: Session, subject_code: str | None, level_match: bool, student_level: int) -> list[dict]:
    q = select(Link).order_by(Link.subject_code, Link.module_no, Link.title)
    if subject_code:
        q = q.where(Link.subject_code == subject_code)
    out = []
    for l in db.scalars(q):
        if level_match and not in_window(l.level, student_level):
            continue
        out.append(
            {
                "link_id": l.link_id, "title": l.title, "url": l.url, "link_type": l.link_type,
                "provider_or_channel": l.provider_or_channel, "level": l.level, "language": l.language,
                "duration_min": l.duration_min, "module_no": l.module_no,
                "source_name": l.source_name, "date_checked": l.date_checked.isoformat() if l.date_checked else None,
            }
        )
    return out


def list_vtu_links(db: Session) -> list[dict]:
    return [{"title": v.title, "url": v.url, "resource_type": v.resource_type} for v in db.scalars(select(VtuLink).order_by(VtuLink.title))]


def best_link_for_subject(db: Session, subject_code: str, student_level: int) -> LinkDTO | None:
    """Recommended link on a task (feature 42): closest level to the student, then the shortest."""
    candidates = [l for l in db.scalars(select(Link).where(Link.subject_code == subject_code)) if in_window(l.level, student_level)]
    if not candidates:
        return None
    lo, _ = level_window(student_level)
    best = min(candidates, key=lambda l: (abs(level_index(l.level) - lo), l.duration_min or 10**6, l.link_id))
    return LinkDTO(best.title, best.url, best.duration_min)
