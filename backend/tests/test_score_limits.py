"""Regression: /api/score must never 500 on deep graphs (scoring recursion depth grows with chain length)."""

import pytest
from fastapi.testclient import TestClient

from app.main import MAX_NODES, app

client = TestClient(app, raise_server_exceptions=False)


def chain(n: int, kind: str) -> dict:
    """thesis <- n1 <- n2 ... : a single path as deep as the graph is large."""
    node_kind = "claim" if kind == "supports" else "counter"
    nodes = [{"id": "n0", "kind": "thesis", "text": "t"}]
    nodes += [{"id": f"n{i}", "kind": node_kind, "text": "x"} for i in range(1, n)]
    edges = [{"source": f"n{i + 1}", "target": f"n{i}", "kind": kind} for i in range(n - 1)]
    return {"nodes": nodes, "edges": edges}


@pytest.mark.parametrize("kind", ["supports", "attacks"])
def test_deepest_allowed_chain_is_scored(kind):
    r = client.post("/api/score", json=chain(MAX_NODES, kind))
    assert r.status_code == 200
    assert 0 <= r.json()["score"]["overall"] <= 100


@pytest.mark.parametrize("kind", ["supports", "attacks"])
@pytest.mark.parametrize("n", [MAX_NODES + 1, 1000, 5000])
def test_oversized_graph_is_rejected_not_crashed(kind, n):
    r = client.post("/api/score", json=chain(n, kind))
    assert r.status_code == 422
