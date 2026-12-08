"""Text matching for the top-bar search. Standard library only."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

# Short forms students type. Plain initials (e.g. "cn" for Computer Networks) are handled automatically.
ALIASES = {
    "dbms": "database management", "os": "operating system", "dsa": "data structure", "ds": "data structure",
    "daa": "analysis design algorithm", "ada": "analysis design algorithm", "oop": "object oriented",
    "oops": "object oriented", "se": "software engineering", "ml": "machine learning",
    "ai": "artificial intelligence", "toc": "theory computation", "maths": "mathematics",
}
_SKIP = {"and", "of", "the", "for", "to", "in", "with", "on", "a", "an"}


def normalize(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9+#]+", (text or "").lower()))


def _all_prefix(tokens: list[str], words: list[str]) -> bool:
    """Every typed word starts some word of the text. A number must match exactly (module 1 is not module 10)."""
    return all(any(w == t if t.isdigit() else w.startswith(t) for w in words) for t in tokens)


def _close(token: str, words: list[str]) -> bool:
    if len(token) < 4:
        return any(w.startswith(token) for w in words)
    return any(SequenceMatcher(None, token, w).ratio() >= 0.8 for w in words)


def score(query: str, name: str, code: str = "", extra: str = "") -> int:
    """0 means no match; higher means a better match."""
    q = normalize(query)
    if not q:
        return 0
    n, c = normalize(name), normalize(code).replace(" ", "")
    words, tokens = n.split(), q.split()
    compact = q.replace(" ", "")
    if q == n or (c and compact == c):
        return 100
    if n.startswith(q):
        return 90
    if c and len(compact) >= 3 and c.startswith(compact):
        return 85
    if _all_prefix(tokens, words):
        return 80
    if len(compact) >= 2 and compact == "".join(w[0] for w in words if w not in _SKIP):
        return 75

    expanded = " ".join(ALIASES.get(t, t) for t in tokens).split()
    if expanded != tokens and _all_prefix(expanded, words):
        return 70
    if len(q) >= 3 and q in n:
        return 60
    everything = words + normalize(extra).split() + ([c] if c else [])
    if _all_prefix(tokens, everything) or _all_prefix(expanded, everything):
        return 30
    if any(len(t) >= 4 for t in tokens) and all(_close(t, words) for t in tokens):
        return 20  # spelling mistake
    return 0
