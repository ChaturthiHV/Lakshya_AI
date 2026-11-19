"""Five competency levels (feature 4). Pure functions, no database.

Named assumptions (the report must call them assumptions, not findings):
- quiz accuracy counts 70% and the student's own 1-5 rating 30% when a skill has quiz questions;
- with no questions the self rating alone decides, and it is capped at CAP_WITHOUT_QUIZ because nothing
  was checked;
- cut-offs on the 0..1 score: 0.20, 0.40, 0.60, 0.80.
"""
from __future__ import annotations

QUIZ_WEIGHT = 0.7
SELF_WEIGHT = 0.3
CAP_WITHOUT_QUIZ = 2  # developing
CUTOFFS = (0.20, 0.40, 0.60, 0.80)  # below the first -> level 0 ... at or above the last -> level 4


def self_fraction(rating: int) -> float:
    return (max(1, min(5, rating)) - 1) / 4


def level_from_score(score: float) -> int:
    level = 0
    for cut in CUTOFFS:
        if score >= cut:
            level += 1
    return level


def compute_level(correct: int, total: int, rating: int | None) -> int:
    """correct/total are quiz answers for this skill; rating is the 1-5 self rating (None if skipped)."""
    if total > 0:
        acc = correct / total
        if rating is None:
            return level_from_score(acc)
        return level_from_score(QUIZ_WEIGHT * acc + SELF_WEIGHT * self_fraction(rating))
    if rating is None:
        return 0
    return min(level_from_score(self_fraction(rating)), CAP_WITHOUT_QUIZ)
