"""One short key per study topic, so the planner can tell that "Revise DBMS" and "DBMS: Module 3" are the same subject."""
from __future__ import annotations

import re

_PREFIXES = ("last look before the test:", "practice questions:", "revise ", "revision:")


def topic_key(title: str) -> str:
    t = re.sub(r"\s*\((part \d+|cont\.)\)\s*$", "", (title or "").strip().lower())
    for p in _PREFIXES:
        if t.startswith(p):
            t = t[len(p):].strip()
    return t.split(":")[0].strip()
