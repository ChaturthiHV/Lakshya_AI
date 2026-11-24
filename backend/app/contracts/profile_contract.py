"""Shapes and constants other modules may rely on from the student module."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

# The five competency levels (feature 4), stored as 0-4.
LEVEL_KEYS = ("none", "beginner", "developing", "competent", "proficient")
LEVEL_NONE, LEVEL_BEGINNER, LEVEL_DEVELOPING, LEVEL_COMPETENT, LEVEL_PROFICIENT = range(5)


def level_index(key: str | int | None) -> int:
    """Turn a level key ('beginner') or number into 0-4. Unknown values become 0."""
    if isinstance(key, int):
        return max(0, min(4, key))
    try:
        return LEVEL_KEYS.index(str(key or "").lower())
    except ValueError:
        return 0


@dataclass
class ProfileDTO:
    user_id: uuid.UUID
    pseudonym_id: str
    branch: str | None = None
    semester: int | None = None
    interests: list[str] = field(default_factory=list)
    weekly_hours: float | None = None
    career_goal_id: str | None = None
    career_goal_ids: list[str] = field(default_factory=list)
    skill_ids: list[str] = field(default_factory=list)
    gemini_allowed: bool = False
