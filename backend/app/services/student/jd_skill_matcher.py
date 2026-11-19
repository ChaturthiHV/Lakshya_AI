"""Matches skill phrases found in a job description to the skill catalog with RapidFuzz (feature 83)."""
from __future__ import annotations

from dataclasses import dataclass

from rapidfuzz import fuzz, process

MATCH_CUTOFF = 85  # named assumption: WRatio percent needed to accept a match


@dataclass
class Match:
    skill_id: str
    name: str
    score: float
    importance: str  # must | good


def _norm(s: str) -> str:
    return " ".join(s.lower().replace("/", " ").replace("-", " ").split())


def match_phrases(phrases: list[tuple[str, str]], catalog: list[tuple[str, str]], cutoff: float = MATCH_CUTOFF) -> list[Match]:
    """phrases: [(text, importance)]; catalog: [(skill_id, name)]. One result per skill: best score wins and
    'must' beats 'good'. Phrases that match nothing are dropped (the student can add skills by hand)."""
    if not catalog:
        return []
    choices = {sid: _norm(name) for sid, name in catalog}
    names = dict(catalog)
    best: dict[str, Match] = {}
    for text, importance in phrases:
        q = _norm(text)
        if not q:
            continue
        hit = process.extractOne(q, choices, scorer=fuzz.WRatio, score_cutoff=cutoff)
        if hit is None:
            continue
        _, score, sid = hit
        cur = best.get(sid)
        if cur is None:
            best[sid] = Match(sid, names[sid], round(float(score), 1), importance)
        else:
            cur.score = max(cur.score, round(float(score), 1))
            if importance == "must":
                cur.importance = "must"
    return sorted(best.values(), key=lambda m: (m.importance != "must", -m.score, m.name))
