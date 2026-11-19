import networkx as nx

from app.services.academics.prerequisite_blocker import is_blocked, unmet_prerequisites
from planner import config as C

G = nx.DiGraph([("db", "sql"), ("sql", "orm")])


def test_blocked_until_prerequisite_reaches_minimum_level():
    assert unmet_prerequisites(G, "sql", {}) == ["db"]
    assert unmet_prerequisites(G, "sql", {"db": C.PREREQ_MIN_LEVEL - 1}) == ["db"]
    assert not is_blocked(G, "sql", {"db": C.PREREQ_MIN_LEVEL})


def test_only_direct_prerequisites_reported():
    assert unmet_prerequisites(G, "orm", {}) == ["sql"]


def test_skill_without_prerequisites_is_free():
    assert not is_blocked(G, "db", {})
    assert not is_blocked(G, "not-in-graph", {})
