"""Deterministic eval metrics: model graph vs reference graph, given a node matching.

The LLM judge only says which model node corresponds to which reference node (by meaning).
Everything below is plain code, so the numbers are reproducible from the saved matching.
"""

from app.models import ArgumentGraph


def _accepts_kind(ref_node: dict, kind: str) -> bool:
    return kind == ref_node["kind"] or kind in ref_node.get("alt_kinds", [])


def _accepted_evidence_types(ref_node: dict) -> set[str]:
    types = set(ref_node.get("alt_evidence_types", []))
    if ref_node.get("evidence_type"):
        types.add(ref_node["evidence_type"])
    return types


def _ratio(num: int, den: int) -> float | None:
    return None if den == 0 else num / den


def _norm(s: str) -> str:
    return " ".join(s.split())


def compute_metrics(ref: dict, text: str, raw: ArgumentGraph, graph: ArgumentGraph,
                    matching: dict[str, str | None]) -> dict:
    """matching: model node id -> reference node id or None. Must be one-to-one (see enforce_one_to_one)."""
    ref_nodes = {n["id"]: n for n in ref["nodes"]}
    model_nodes = {n.id: n for n in graph.nodes}
    pairs = {m: r for m, r in matching.items() if r is not None and m in model_nodes and r in ref_nodes}

    required = [r for r, n in ref_nodes.items() if not n.get("optional")]
    matched_refs = set(pairs.values())

    kind_ok = sum(_accepts_kind(ref_nodes[r], model_nodes[m].kind) for m, r in pairs.items())

    ev_pairs = [(m, r) for m, r in pairs.items()
                if model_nodes[m].kind == "evidence" and _accepts_kind(ref_nodes[r], "evidence")]
    ev_ok = sum(model_nodes[m].evidence_type in _accepted_evidence_types(ref_nodes[r]) for m, r in ev_pairs)

    invented_evidence = [m for m, n in model_nodes.items() if n.kind == "evidence"
                         and (m not in pairs or not _accepts_kind(ref_nodes[pairs[m]], "evidence"))]

    # Edges: translate model edges into reference ids; direction and kind must match.
    ref_edges = ref["edges"]
    used: set[int] = set()
    edges_ok = 0
    for e in graph.edges:
        s, t = pairs.get(e.source), pairs.get(e.target)
        if s is None or t is None:
            continue
        for i, re_ in enumerate(ref_edges):
            if i in used:
                continue
            if re_["source"] == s and re_["kind"] == e.kind and t in [re_["target"], *re_.get("alt_targets", [])]:
                used.add(i)
                edges_ok += 1
                break
    required_edges = [i for i, re_ in enumerate(ref_edges) if not re_.get("optional")]
    edge_recall_hits = sum(1 for i in used if i in required_edges)
    edge_p = _ratio(edges_ok, len(graph.edges))
    edge_r = _ratio(edge_recall_hits, len(required_edges))
    if edge_r == 0:  # includes "model returned no edges at all": that is a failure, not "not applicable"
        edge_f1 = 0.0
    elif edge_p is None or edge_r is None:
        edge_f1 = None
    else:
        edge_f1 = 2 * edge_p * edge_r / (edge_p + edge_r)

    norm_text = _norm(text)
    verbatim = sum(1 for n in graph.nodes if n.source_quote and _norm(n.source_quote) in norm_text)

    return {
        "node_recall": _ratio(sum(1 for r in required if r in matched_refs), len(required)),
        "node_precision": _ratio(len(pairs), len(model_nodes)),
        "kind_accuracy": _ratio(kind_ok, len(pairs)),
        "evidence_type_accuracy": _ratio(ev_ok, len(ev_pairs)),
        "evidence_type_pairs": len(ev_pairs),
        "edge_precision": edge_p,
        "edge_recall": edge_r,
        "edge_f1": edge_f1,
        "quote_verbatim": _ratio(verbatim, len(graph.nodes)),
        "one_thesis": sum(n.kind == "thesis" for n in raw.nodes) == 1,
        "invented_evidence": len(invented_evidence),
        "model_nodes": len(model_nodes),
        "ref_nodes": len(required),
    }


def reference_variants(ref: dict) -> list[tuple[str, dict]]:
    """The main reference plus alternative readings ("variants"), each a full graph.

    Variants reuse node ids for the same ideas (same text and quote), so one judge matching serves all of them.
    """
    out = [("main", {"nodes": ref["nodes"], "edges": ref["edges"]})]
    out += [(v["name"], v) for v in ref.get("variants", [])]
    return out


def judge_nodes(ref: dict) -> list[dict]:
    """Union of nodes over all variants, by id: what the judge matches against."""
    seen: dict[str, dict] = {}
    for _, v in reference_variants(ref):
        for n in v["nodes"]:
            seen.setdefault(n["id"], n)
    return list(seen.values())


def best_variant(ref: dict, text: str, raw: ArgumentGraph, graph: ArgumentGraph,
                 matching: dict[str, str | None]) -> tuple[str, dict, dict]:
    """Score against every variant and keep the one the model output fits best."""
    def key(m: dict) -> float:
        return sum(m[k] or 0 for k in ("node_recall", "node_precision", "kind_accuracy", "edge_f1"))

    scored = [(name, v, compute_metrics(v, text, raw, graph, matching)) for name, v in reference_variants(ref)]
    return max(scored, key=lambda s: key(s[2]))


def enforce_one_to_one(matching: dict[str, str | None]) -> dict[str, str | None]:
    """If the judge maps two model nodes to one reference node, keep only the first (duplicates are errors)."""
    taken: set[str] = set()
    out: dict[str, str | None] = {}
    for m, r in matching.items():
        if r is not None and r in taken:
            out[m] = None
        else:
            out[m] = r
            if r is not None:
                taken.add(r)
    return out
