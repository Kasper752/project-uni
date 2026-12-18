"""Compare two eval runs offline (no API calls).

Usage (from backend/): .venv/bin/python -m eval.compare runs/<before> runs/<after>

Prints mean metrics per run with the run-to-run noise of the baseline, and per-text deltas.
"""

import json
import statistics
import sys
from pathlib import Path

from .run_eval import EVAL_DIR

KEYS = ["node_recall", "node_precision", "kind_accuracy", "evidence_type_accuracy", "edge_f1", "quote_verbatim"]


def load(run: str) -> list[dict]:
    d = Path(run) if Path(run).is_absolute() else EVAL_DIR / run
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(d.glob("*_r*.json"))]


def mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.mean(xs) if xs else None


def per_case(rs: list[dict], key: str) -> dict[str, float | None]:
    return {c: mean([r["metrics"][key] for r in rs if r["case"] == c]) for c in sorted({r["case"] for r in rs})}


def rep_noise(rs: list[dict], key: str) -> float | None:
    """Mean |rep1 - rep2| over texts: how much the metric moves with no change at all."""
    diffs = []
    for c in {r["case"] for r in rs}:
        vals = [r["metrics"][key] for r in rs if r["case"] == c and r["metrics"][key] is not None]
        if len(vals) == 2:
            diffs.append(abs(vals[0] - vals[1]))
    return mean(diffs)


def f(v) -> str:
    return "—" if v is None else f"{v:.2f}"


def main() -> None:
    a, b = load(sys.argv[1]), load(sys.argv[2])
    print(f"before: {sys.argv[1]} (prompt {a[0].get('prompt_sha', '?')}), "
          f"after: {sys.argv[2]} (prompt {b[0].get('prompt_sha', '?')})\n")
    print(f"| метрика | до | после | Δ | шум повторов (до) |\n|---|---|---|---|---|")
    for k in KEYS:
        ma, mb = mean([r["metrics"][k] for r in a]), mean([r["metrics"][k] for r in b])
        d = None if ma is None or mb is None else mb - ma
        print(f"| {k} | {f(ma)} | {f(mb)} | {'—' if d is None else f'{d:+.2f}'} | {f(rep_noise(a, k))} |")
    for k, label in [("invented_evidence", "выдуманных evidence"), ("model_nodes", "узлов в графе")]:
        print(f"| {label} (сумма) | {sum(r['metrics'][k] for r in a)} | {sum(r['metrics'][k] for r in b)} | | |")
    print(f"| один тезис | {sum(r['metrics']['one_thesis'] for r in a)}/{len(a)} | "
          f"{sum(r['metrics']['one_thesis'] for r in b)}/{len(b)} | | |")

    print("\n| текст | точность узлов до → после | F1 связей до → после |\n|---|---|---|")
    pa, pb = per_case(a, "node_precision"), per_case(b, "node_precision")
    ea, eb = per_case(a, "edge_f1"), per_case(b, "edge_f1")
    for c in pa:
        print(f"| {c} | {f(pa[c])} → {f(pb.get(c))} | {f(ea[c])} → {f(eb.get(c))} |")


if __name__ == "__main__":
    main()
