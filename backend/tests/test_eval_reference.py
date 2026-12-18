"""Sanity checks for hand-made reference graphs in eval/reference.

They guard the eval against typos after manual edits: a broken reference silently corrupts every metric.
"""

import json
from pathlib import Path
from typing import get_args

import pytest

from app.models import ArgumentGraph, EvidenceType, NodeKind
from eval.metrics import reference_variants

EVAL_DIR = Path(__file__).resolve().parent.parent / "eval"
CASES = sorted((EVAL_DIR / "reference").glob("*.json"))


def test_every_text_has_reference():
    texts = {p.stem for p in (EVAL_DIR / "texts").glob("*.txt")}
    refs = {p.stem for p in CASES}
    assert texts == refs


def check_graph(g: dict, text: str):
    ArgumentGraph.model_validate(g)  # base schema; extra eval fields are ignored
    nodes = {n["id"]: n for n in g["nodes"]}
    assert len(nodes) == len(g["nodes"]), "duplicate node id"
    assert [n["kind"] for n in g["nodes"]].count("thesis") == 1

    for n in g["nodes"]:
        if n.get("implicit"):  # a thesis nobody said out loud has no quote
            assert n["source_quote"] is None
        else:
            assert n["source_quote"] in text, f"{n['id']}: quote is not verbatim"
        if n["kind"] == "evidence":
            assert n["evidence_type"], f"{n['id']}: evidence without type"
        assert set(n.get("alt_kinds", [])) <= set(get_args(NodeKind))
        assert set(n.get("alt_evidence_types", [])) <= set(get_args(EvidenceType))

    for e in g["edges"]:
        assert e["source"] in nodes and e["target"] in nodes
        for t in e.get("alt_targets", []):
            assert t in nodes
        src = nodes[e["source"]]
        assert src["kind"] != "thesis", "thesis must not be an edge source"
        if e["kind"] == "attacks":
            assert src["kind"] in ("counter", "rebuttal"), f"{e}: attacks from {src['kind']}"

    linked = {e["source"] for e in g["edges"]} | {e["target"] for e in g["edges"]}
    assert set(nodes) <= linked, "reference has an isolated node"


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_reference_is_consistent(path: Path):
    ref = json.loads(path.read_text())
    text = (EVAL_DIR / "texts" / f"{path.stem}.txt").read_text()
    by_id: dict[str, dict] = {}
    for name, g in reference_variants(ref):
        check_graph(g, text)
        for n in g["nodes"]:  # the judge sees one node per id, so variants must agree on meaning
            first = by_id.setdefault(n["id"], n)
            assert (first["text"], first["source_quote"]) == (n["text"], n["source_quote"]), f"{name}/{n['id']}"
