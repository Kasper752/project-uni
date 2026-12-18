import json
from pathlib import Path

from app.models import ArgumentGraph
from eval.metrics import compute_metrics, enforce_one_to_one

EVAL_DIR = Path(__file__).resolve().parent.parent / "eval"
CASE = "04_dorm_quiet"  # has data/anecdote evidence, counters and rebuttals
REF = json.loads((EVAL_DIR / "reference" / f"{CASE}.json").read_text())
TEXT = (EVAL_DIR / "texts" / f"{CASE}.txt").read_text()


def ref_as_model() -> ArgumentGraph:
    return ArgumentGraph.model_validate(REF)


def identity(graph: ArgumentGraph) -> dict:
    return {n.id: n.id for n in graph.nodes}


def test_reference_against_itself_is_perfect():
    g = ref_as_model()
    m = compute_metrics(REF, TEXT, g, g, identity(g))
    for k in ["node_recall", "node_precision", "kind_accuracy", "evidence_type_accuracy", "edge_f1", "quote_verbatim"]:
        assert m[k] == 1.0, k
    assert m["one_thesis"] and m["invented_evidence"] == 0


def test_reversed_edge_is_wrong():
    g = ref_as_model()
    e = g.edges[0]
    e.source, e.target = e.target, e.source
    m = compute_metrics(REF, TEXT, g, g, identity(g))
    assert m["edge_precision"] < 1 and m["edge_recall"] < 1


def test_alt_evidence_type_is_accepted_other_is_not():
    g = ref_as_model()
    n2 = next(n for n in g.nodes if n.id == "n2")
    n2.evidence_type = "anecdote"  # listed in alt_evidence_types
    assert compute_metrics(REF, TEXT, g, g, identity(g))["evidence_type_accuracy"] == 1.0
    n2.evidence_type = "expert"
    assert compute_metrics(REF, TEXT, g, g, identity(g))["evidence_type_accuracy"] == 0.5


def test_duplicate_node_lowers_precision_not_recall():
    g = ref_as_model()
    dup = g.nodes[1].model_copy(update={"id": "x1"})
    g.nodes.append(dup)
    matching = enforce_one_to_one({**identity(g), "x1": g.nodes[1].id})
    assert matching["x1"] is None
    m = compute_metrics(REF, TEXT, g, g, matching)
    assert m["node_recall"] == 1.0 and m["node_precision"] < 1.0


def test_invented_evidence_and_bad_quote_are_counted():
    g = ref_as_model()
    n4 = next(n for n in g.nodes if n.id == "n4")  # a counter in the reference
    n4.kind, n4.evidence_type, n4.source_quote = "evidence", "data", "этой фразы нет в тексте"
    m = compute_metrics(REF, TEXT, g, g, identity(g))
    assert m["invented_evidence"] == 1
    assert m["quote_verbatim"] < 1.0
    assert m["kind_accuracy"] < 1.0


def test_two_theses_flagged():
    g = ref_as_model()
    next(n for n in g.nodes if n.kind == "claim" or n.kind == "counter").kind = "thesis"
    assert compute_metrics(REF, TEXT, g, g, identity(g))["one_thesis"] is False


def test_no_edges_at_all_is_zero_f1():
    g = ref_as_model()
    g.edges = []
    assert compute_metrics(REF, TEXT, g, g, identity(g))["edge_f1"] == 0.0


def test_best_variant_picks_the_reading_the_model_followed():
    from eval.metrics import best_variant, reference_variants
    ref = json.loads((EVAL_DIR / "reference" / "06_ai_sarcasm_chat.json").read_text())
    text = (EVAL_DIR / "texts" / "06_ai_sarcasm_chat.txt").read_text()
    for name, v in reference_variants(ref):
        g = ArgumentGraph.model_validate(v)
        chosen, _, m = best_variant(ref, text, g, g, identity(g))
        assert chosen == name
        assert m["kind_accuracy"] == 1.0 and m["edge_f1"] == 1.0
