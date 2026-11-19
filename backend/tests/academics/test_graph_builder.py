import networkx as nx

from app.services.academics import graph_builder


def g(edges):
    d = nx.DiGraph()
    d.add_edges_from(edges)
    return d


def test_closure_is_transitive():
    graph = g([("a", "b"), ("b", "c"), ("x", "c")])
    assert graph_builder.prerequisite_closure(graph, "c") == {"a", "b", "x"}
    assert graph_builder.prerequisite_closure(graph, "a") == set()
    assert graph_builder.prerequisite_closure(graph, "unknown") == set()


def test_cycle_detection():
    assert not graph_builder.has_cycle(g([("a", "b"), ("b", "c")]))
    assert graph_builder.has_cycle(g([("a", "b"), ("b", "a")]))


def test_direct_prerequisites_sorted():
    assert graph_builder.direct_prerequisites(g([("b", "c"), ("a", "c")]), "c") == ["a", "b"]
