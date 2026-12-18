"""Retry on an edgeless graph, tested with a fake client (no API calls)."""

from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from app import extractor
from app.models import ArgumentGraph, Edge, Node


class FakeUsage(BaseModel):
    input_tokens: int
    output_tokens: int


def graph(edges: list[Edge]) -> ArgumentGraph:
    return ArgumentGraph(
        nodes=[Node(id="n1", kind="thesis", text="T"), Node(id="n2", kind="claim", text="C")],
        edges=edges,
    )


GOOD = graph([Edge(source="n2", target="n1", kind="supports")])
EDGELESS = graph([])
DANGLING = graph([Edge(source="n2", target="n9", kind="supports")])  # cleaned away -> no usable edge


class FakeClient:
    def __init__(self, answers: list[ArgumentGraph]):
        self.answers = list(answers)
        self.calls = 0
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **kwargs):
        self.calls += 1
        return SimpleNamespace(stop_reason="end_turn", parsed_output=self.answers.pop(0),
                               usage=FakeUsage(input_tokens=100, output_tokens=10))


def test_good_graph_is_not_retried():
    client = FakeClient([GOOD])
    g, usage = extractor.extract_graph_with_usage("x", client)
    assert client.calls == 1 and g.edges and usage.input_tokens == 100


@pytest.mark.parametrize("bad", [EDGELESS, DANGLING], ids=["no_edges", "dangling_edges"])
def test_edgeless_graph_is_retried_once(bad):
    client = FakeClient([bad, GOOD])
    g, usage = extractor.extract_graph_with_usage("x", client)
    assert client.calls == 2 and g.edges
    assert (usage.input_tokens, usage.output_tokens) == (200, 20)  # cost of both attempts is counted


def test_gives_up_after_max_attempts_and_returns_graph():
    client = FakeClient([EDGELESS] * extractor.MAX_ATTEMPTS)
    g, _ = extractor.extract_graph_with_usage("x", client)
    assert client.calls == extractor.MAX_ATTEMPTS and g.nodes and not g.edges


def test_single_node_graph_is_not_retried():
    one = ArgumentGraph(nodes=[Node(id="n1", kind="thesis", text="T")], edges=[])
    client = FakeClient([one])
    extractor.extract_graph_with_usage("x", client)
    assert client.calls == 1
