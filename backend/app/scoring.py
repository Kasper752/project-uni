"""Deterministic scoring of an argument graph. No LLM here: same graph -> same score.

Model:
  * evidence gets a base weight by its type (data is stronger than an anecdote);
  * a claim / thesis is as strong as its supporters, combined with noisy-OR:
    strength = 1 - prod(1 - SUPPORT_TRANSFER * s_i); no supporters -> 0;
  * a counter-argument or rebuttal without supporters is a bare assertion (BARE_ASSERTION);
  * every attack weakens the target: s *= (1 - ATTACK_IMPACT * s_attacker);
  * edges inside a cycle (A rests on B, B on A) are ignored: circular reasoning adds nothing.

Overall = 50% thesis strength + 30% coverage (claims that have support)
        + 20% responsiveness (counter-arguments that were answered); 0 if there is no thesis.
"""

from collections import defaultdict

from .models import ArgumentGraph, Edge, Issue, Node, Score

EVIDENCE_WEIGHT = {
    "data": 0.9,
    "expert": 0.8,
    "logic": 0.6,
    "example": 0.5,
    "analogy": 0.4,
    "anecdote": 0.3,
}
DEFAULT_EVIDENCE_WEIGHT = 0.5
SUPPORT_TRANSFER = 0.9
BARE_ASSERTION = 0.3
ATTACK_IMPACT = 0.5
WEAK_EVIDENCE = {"anecdote", "analogy"}

W_THESIS, W_COVERAGE, W_RESPONSIVENESS = 0.5, 0.3, 0.2


def clean_graph(graph: ArgumentGraph) -> ArgumentGraph:
    """Drop duplicate nodes, dangling edges, self-loops and duplicate edges."""
    nodes: dict[str, Node] = {}
    for n in graph.nodes:
        nodes.setdefault(n.id, n)
    seen: set[tuple[str, str, str]] = set()
    edges: list[Edge] = []
    for e in graph.edges:
        key = (e.source, e.target, e.kind)
        if e.source in nodes and e.target in nodes and e.source != e.target and key not in seen:
            seen.add(key)
            edges.append(e)
    return ArgumentGraph(nodes=list(nodes.values()), edges=edges)


def _cycles(graph: ArgumentGraph) -> list[set[str]]:
    """Groups of nodes that depend on each other in a circle (strongly connected components, size > 1).

    Iterative Kosaraju: no recursion, so graph depth is not limited by Python's stack.
    """
    succ: dict[str, list[str]] = defaultdict(list)
    pred: dict[str, list[str]] = defaultdict(list)
    for e in graph.edges:
        succ[e.source].append(e.target)
        pred[e.target].append(e.source)

    order: list[str] = []
    seen: set[str] = set()
    for root in sorted(n.id for n in graph.nodes):
        if root in seen:
            continue
        seen.add(root)
        stack = [(root, iter(succ[root]))]
        while stack:
            node, it = stack[-1]
            nxt = next((m for m in it if m not in seen), None)
            if nxt is None:
                order.append(node)
                stack.pop()
            else:
                seen.add(nxt)
                stack.append((nxt, iter(succ[nxt])))

    component: dict[str, int] = {}
    groups: list[set[str]] = []
    for root in reversed(order):
        if root in component:
            continue
        group, todo = set(), [root]
        component[root] = len(groups)
        while todo:
            node = todo.pop()
            group.add(node)
            for m in pred[node]:
                if m not in component:
                    component[m] = len(groups)
                    todo.append(m)
        groups.append(group)
    return [grp for grp in groups if len(grp) > 1]


def _strengths(graph: ArgumentGraph) -> dict[str, float]:
    """Strength of every node. Edges inside a cycle are ignored: circular reasoning adds nothing.

    Ignoring the whole cycle (not "the edge where the walk happened to enter it") makes the result
    independent of the order of nodes and edges.
    """
    in_cycle = {node: i for i, grp in enumerate(_cycles(graph)) for node in grp}
    edges = [e for e in graph.edges
             if not (e.source in in_cycle and in_cycle.get(e.target) == in_cycle[e.source])]

    by_id = {n.id: n for n in graph.nodes}
    supporters: dict[str, list[str]] = defaultdict(list)
    attackers: dict[str, list[str]] = defaultdict(list)
    dependents: dict[str, list[str]] = defaultdict(list)
    waiting = {n.id: 0 for n in graph.nodes}
    for e in edges:
        (supporters if e.kind == "supports" else attackers)[e.target].append(e.source)
        dependents[e.source].append(e.target)
        waiting[e.target] += 1

    # The remaining graph is acyclic: compute in topological order (Kahn), each node after its inputs.
    strength: dict[str, float] = {}
    ready = sorted(nid for nid, k in waiting.items() if k == 0)
    while ready:
        node_id = ready.pop()
        node = by_id[node_id]
        sups = sorted(strength[s] for s in supporters[node_id])  # sorted: float result independent of order
        if node.kind == "evidence":
            base = EVIDENCE_WEIGHT.get(node.evidence_type or "", DEFAULT_EVIDENCE_WEIGHT)
            if sups:  # evidence can itself be backed, e.g. a study behind a figure
                base = 1 - (1 - base) * _noisy_or_rest(sups)
        elif sups:
            base = 1 - _noisy_or_rest(sups)
        elif node.kind in ("counter", "rebuttal"):
            base = BARE_ASSERTION
        else:
            base = 0.0
        for a in sorted(strength[a] for a in attackers[node_id]):
            base *= 1 - ATTACK_IMPACT * a
        strength[node_id] = base
        for d in dependents[node_id]:
            waiting[d] -= 1
            if waiting[d] == 0:
                ready.append(d)

    return {n.id: round(strength[n.id], 3) for n in graph.nodes}


def _noisy_or_rest(values: list[float]) -> float:
    rest = 1.0
    for v in values:
        rest *= 1 - SUPPORT_TRANSFER * v
    return rest


def score_graph(graph: ArgumentGraph) -> Score:
    graph = clean_graph(graph)
    strengths = _strengths(graph)
    theses = [n for n in graph.nodes if n.kind == "thesis"]
    claims = [n for n in graph.nodes if n.kind in ("thesis", "claim")]
    counters = [n for n in graph.nodes if n.kind == "counter"]

    supported = {e.target for e in graph.edges if e.kind == "supports"}
    attacked = {e.target for e in graph.edges if e.kind == "attacks"}

    thesis_strength = max((strengths[t.id] for t in theses), default=0.0)
    coverage = sum(c.id in supported for c in claims) / len(claims) if claims else 0.0
    responsiveness = (
        sum(c.id in attacked for c in counters) / len(counters) if counters else 1.0
    )
    overall = W_THESIS * thesis_strength + W_COVERAGE * coverage + W_RESPONSIVENESS * responsiveness
    if not theses:  # nothing is being argued for: coverage and answers alone must not earn points
        overall = 0.0

    return Score(
        overall=round(100 * overall),
        thesis_strength=round(100 * thesis_strength),
        coverage=round(100 * coverage),
        responsiveness=round(100 * responsiveness),
        node_strength=strengths,
    )


def find_issues(graph: ArgumentGraph) -> list[Issue]:
    graph = clean_graph(graph)
    by_id = {n.id: n for n in graph.nodes}
    supporters: dict[str, list[str]] = defaultdict(list)
    attackers: dict[str, list[str]] = defaultdict(list)
    linked: set[str] = set()
    for e in graph.edges:
        (supporters if e.kind == "supports" else attackers)[e.target].append(e.source)
        linked.update((e.source, e.target))

    issues: list[Issue] = []
    theses = [n for n in graph.nodes if n.kind == "thesis"]
    if not theses:
        issues.append(Issue(node_id=None, type="no_thesis", severity="high",
                            message="Не найден центральный тезис."))
    elif len(theses) > 1:
        issues.append(Issue(node_id=None, type="many_theses", severity="medium",
                            message=f"Тезисов несколько ({len(theses)}): аргумент расфокусирован."))

    for n in graph.nodes:
        sups = supporters[n.id]
        if n.kind in ("thesis", "claim") and not sups:
            issues.append(Issue(node_id=n.id, type="unsupported", severity="high",
                                message="Утверждение ничем не подкреплено."))
        elif n.kind in ("thesis", "claim") and len(sups) == 1:
            issues.append(Issue(node_id=n.id, type="single_support", severity="low",
                                message="Держится на единственном доводе."))
        if n.kind in ("thesis", "claim") and sups and all(
            by_id[s].kind == "evidence" and by_id[s].evidence_type in WEAK_EVIDENCE for s in sups
        ):
            issues.append(Issue(node_id=n.id, type="weak_evidence", severity="medium",
                                message="Опора только на личный опыт или аналогии."))
        if n.kind == "counter" and not attackers[n.id]:
            issues.append(Issue(node_id=n.id, type="unanswered_counter", severity="high",
                                message="Возражение осталось без ответа."))
        if n.id not in linked and len(graph.nodes) > 1:
            issues.append(Issue(node_id=n.id, type="orphan", severity="medium",
                                message="Узел не связан с остальным аргументом."))

    for grp in _cycles(graph):
        ids = sorted(grp)
        issues.append(Issue(node_id=ids[0], type="circular", severity="medium",
                            message=f"Круговое обоснование ({', '.join(ids)}): узлы опираются друг на друга, "
                                    "эти связи в оценке не учитываются."))

    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(issues, key=lambda i: order[i.severity])
