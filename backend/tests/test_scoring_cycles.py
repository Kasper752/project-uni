"""Regression: the score must not depend on the order of nodes and edges, cycles included.

It used to: the recursive walk cut a cycle wherever it happened to enter it and memoised that cut value
(same graph -> 83 or 50 depending on node order).
"""

import itertools
import json
import random

import pytest

from app.models import ArgumentGraph, Edge, Node
from app.scoring import find_issues, score_graph

N = lambda i, k, t=None: Node(id=i, kind=k, text=i, evidence_type=t)  # noqa: E731
E = lambda s, t, k="supports": Edge(source=s, target=t, kind=k)  # noqa: E731

GRAPHS = {
    # reported repro: A and B support each other, evidence enters the cycle through B
    "support_cycle": ([N("T", "thesis"), N("A", "claim"), N("B", "claim"), N("E", "evidence", "data")],
                      [E("A", "T"), E("B", "A"), E("A", "B"), E("E", "B")]),
    # counter and rebuttal attacking each other
    "attack_cycle": ([N("T", "thesis"), N("C", "counter"), N("R", "rebuttal"), N("E", "evidence", "expert")],
                     [E("E", "T"), E("C", "T", "attacks"), E("R", "C", "attacks"), E("C", "R", "attacks")]),
    # three-node mixed cycle with evidence on two of them
    "mixed_cycle": ([N("T", "thesis"), N("A", "claim"), N("B", "claim"), N("C", "counter"),
                     N("E1", "evidence", "data"), N("E2", "evidence", "anecdote")],
                    [E("A", "T"), E("B", "A"), E("C", "B", "attacks"), E("A", "C"), E("E1", "A"), E("E2", "C"),
                     E("C", "T", "attacks")]),
}


def scores_over_orders(nodes, edges, limit=None):
    orders = list(itertools.product(itertools.permutations(nodes), itertools.permutations(edges)))
    if limit and len(orders) > limit:
        orders = random.Random(0).sample(orders, limit)
    return {json.dumps(score_graph(ArgumentGraph(nodes=list(ns), edges=list(es))).model_dump(), sort_keys=True) for ns, es in orders}


@pytest.mark.parametrize("name", GRAPHS)
def test_score_does_not_depend_on_order(name):
    nodes, edges = GRAPHS[name]
    assert len(scores_over_orders(nodes, edges, limit=3000)) == 1


def test_circular_support_adds_nothing_and_is_reported():
    nodes, edges = GRAPHS["support_cycle"]
    graph = ArgumentGraph(nodes=nodes, edges=edges)
    s = score_graph(graph)
    assert s.node_strength["B"] > 0          # B still has its own evidence
    assert s.node_strength["A"] == 0         # A rests only on the circle A <-> B
    assert any(i.type == "circular" for i in find_issues(graph))


def test_very_deep_chain_has_no_recursion_limit():
    n = 5000
    nodes = [N("n0", "thesis")] + [N(f"n{i}", "claim") for i in range(1, n)]
    edges = [E(f"n{i + 1}", f"n{i}") for i in range(n - 1)]
    score_graph(ArgumentGraph(nodes=nodes, edges=edges))  # must not raise RecursionError
