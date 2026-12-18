from app.demo import DEMO_GRAPH
from app.models import ArgumentGraph, Edge, Node
from app.scoring import clean_graph, find_issues, score_graph


def g(nodes, edges):
    return ArgumentGraph(
        nodes=[Node(id=i, kind=k, text=i, evidence_type=t) for i, k, t in nodes],
        edges=[Edge(source=s, target=t, kind=k) for s, t, k in edges],
    )


def issue_types(graph, node_id=None):
    return {i.type for i in find_issues(graph) if node_id is None or i.node_id == node_id}


def test_bare_thesis_scores_low():
    s = score_graph(g([("t", "thesis", None)], []))
    assert s.thesis_strength == 0
    assert s.coverage == 0
    assert s.responsiveness == 100  # no counters to answer
    assert s.overall == 20


def test_data_beats_anecdote():
    data = score_graph(g([("t", "thesis", None), ("e", "evidence", "data")], [("e", "t", "supports")]))
    anec = score_graph(g([("t", "thesis", None), ("e", "evidence", "anecdote")], [("e", "t", "supports")]))
    assert data.overall > anec.overall


def test_more_support_is_stronger_but_capped():
    one = g([("t", "thesis", None), ("a", "evidence", "data")], [("a", "t", "supports")])
    two = g(
        [("t", "thesis", None), ("a", "evidence", "data"), ("b", "evidence", "data")],
        [("a", "t", "supports"), ("b", "t", "supports")],
    )
    s1, s2 = score_graph(one).thesis_strength, score_graph(two).thesis_strength
    assert s2 > s1
    assert s2 <= 100


def test_answering_a_counter_helps():
    base = [("t", "thesis", None), ("e", "evidence", "data"), ("c", "counter", None)]
    edges = [("e", "t", "supports"), ("c", "t", "attacks")]
    unanswered = g(base, edges)
    answered = g(base + [("r", "rebuttal", None)], edges + [("r", "c", "attacks")])
    assert score_graph(answered).overall > score_graph(unanswered).overall
    assert "unanswered_counter" in issue_types(unanswered, "c")
    assert "unanswered_counter" not in issue_types(answered, "c")


def test_cycle_does_not_hang_or_inflate():
    graph = g([("t", "thesis", None), ("a", "claim", None)], [("a", "t", "supports"), ("t", "a", "supports")])
    s = score_graph(graph)
    assert s.thesis_strength == 0


def test_clean_graph_drops_bad_edges():
    graph = g(
        [("t", "thesis", None), ("t", "claim", None), ("e", "evidence", "data")],
        [("e", "t", "supports"), ("e", "t", "supports"), ("e", "missing", "supports"), ("t", "t", "attacks")],
    )
    cleaned = clean_graph(graph)
    assert len(cleaned.nodes) == 2
    assert len(cleaned.edges) == 1


def test_issues_found():
    graph = g(
        [("t", "thesis", None), ("c", "claim", None), ("x", "claim", None), ("e", "evidence", "anecdote")],
        [("c", "t", "supports"), ("e", "c", "supports")],
    )
    assert "weak_evidence" in issue_types(graph, "c")
    assert "orphan" in issue_types(graph, "x")
    assert "unsupported" in issue_types(graph, "x")
    assert "no_thesis" in issue_types(g([("c", "claim", None)], []))


def test_demo_graph_is_valid_and_mid_range():
    s = score_graph(DEMO_GRAPH)
    assert 30 < s.overall < 90
    assert "unsupported" in issue_types(DEMO_GRAPH, "n8")


def test_graph_without_thesis_scores_zero():
    # Nothing to argue for: coverage and responsiveness alone used to give 20-50 points (empty graph: 20).
    assert score_graph(g([], [])).overall == 0
    assert score_graph(g([("c", "claim", None), ("e", "evidence", "data")], [("e", "c", "supports")])).overall == 0
