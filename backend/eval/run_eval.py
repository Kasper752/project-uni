"""Eval runner: extraction model (Haiku) -> judge matching (Sonnet) -> metrics (code).

Usage (from backend/), costs real API tokens:
    ARGMAP_MODEL=claude-haiku-5-5 .venv/bin/python -m eval.run_eval [--reps 2] [case-substring ...]

Writes eval/runs/<timestamp>/: one JSON per run (graph, matching, metrics, usage) and report.md.
"""

import argparse
import hashlib
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

import anthropic

from app.extractor import MODEL, SYSTEM_PROMPT, extract_graph_with_usage
from app.models import ArgumentGraph
from app.scoring import clean_graph, score_graph

from .judge import JUDGE_MODEL, match_nodes
from .metrics import best_variant, enforce_one_to_one, judge_nodes

EVAL_DIR = Path(__file__).resolve().parent
# USD per 1M tokens (input, output); output includes thinking tokens.
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00)}
PROMPT_SHA = hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()[:8]
METRICS = ["node_recall", "node_precision", "kind_accuracy", "evidence_type_accuracy",
           "edge_f1", "quote_verbatim"]


def cost(model: str, usage) -> float:
    pin, pout = PRICES[model]
    return (usage.input_tokens * pin + usage.output_tokens * pout) / 1e6


def fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "да" if v else "НЕТ"
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v)


def mean(values):
    vals = [v for v in values if v is not None]
    return statistics.mean(vals) if vals else None


def run_case(case: str, rep: int, client, out_dir: Path) -> dict:
    text = (EVAL_DIR / "texts" / f"{case}.txt").read_text(encoding="utf-8")
    ref = json.loads((EVAL_DIR / "reference" / f"{case}.json").read_text(encoding="utf-8"))
    t0 = time.time()
    raw, ex_usage = extract_graph_with_usage(text, client)
    graph = clean_graph(raw)
    model_nodes = [n.model_dump() for n in graph.nodes]
    matching, j_usage = match_nodes(text, judge_nodes(ref), model_nodes, client)
    matching = enforce_one_to_one({n["id"]: matching.get(n["id"]) for n in model_nodes})
    variant, variant_ref, m = best_variant(ref, text, raw, graph, matching)
    m["score_model"] = score_graph(graph).overall
    m["score_ref"] = score_graph(ArgumentGraph.model_validate(variant_ref)).overall
    result = {
        "case": case, "rep": rep, "model": MODEL, "judge": JUDGE_MODEL, "seconds": round(time.time() - t0, 1), "variant": variant, "prompt_sha": PROMPT_SHA,
        "metrics": m, "matching": matching, "graph": graph.model_dump(), "raw_graph": raw.model_dump(),
        "cost_usd": {"extract": cost(MODEL, ex_usage), "judge": cost(JUDGE_MODEL, j_usage)},
        "usage": {"extract": ex_usage.model_dump(), "judge": j_usage.model_dump()},
    }
    (out_dir / f"{case}_r{rep}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def report(results: list[dict], out_dir: Path) -> str:
    cases = sorted({r["case"] for r in results})
    lines = [f"# Eval: {results[0]['model']} (судья {results[0]['judge']}), промпт {PROMPT_SHA}\n",
             f"Прогонов: {len(results)}, текстов: {len(cases)}. Значения по тексту — среднее по повторам.\n",
             "| текст | " + " | ".join(METRICS) + " | один тезис | выдуманных evidence | узлов модель/эталон | оценка модель/эталон |",
             "|---" * (len(METRICS) + 5) + "|"]
    for c in cases:
        rs = [r for r in results if r["case"] == c]
        ms = [r["metrics"] for r in rs]
        cells = [fmt(mean([m[k] for m in ms])) for k in METRICS]
        thesis = "/".join(fmt(m["one_thesis"]) for m in ms)
        invented = "/".join(str(m["invented_evidence"]) for m in ms)
        nodes = "/".join(str(m["model_nodes"]) for m in ms) + f" vs {ms[0]['ref_nodes']}"
        scores = "/".join(str(m["score_model"]) for m in ms) + f" vs {ms[0]['score_ref']}"
        lines.append(f"| {c} | " + " | ".join(cells) + f" | {thesis} | {invented} | {nodes} | {scores} |")
    all_ms = [r["metrics"] for r in results]
    lines.append("| **среднее** | " + " | ".join(fmt(mean([m[k] for m in all_ms])) for k in METRICS)
                 + f" | {sum(m['one_thesis'] for m in all_ms)}/{len(all_ms)} | "
                 + f"{sum(m['invented_evidence'] for m in all_ms)} | | |")
    total = sum(r["cost_usd"]["extract"] + r["cost_usd"]["judge"] for r in results)
    ex = sum(r["cost_usd"]["extract"] for r in results)
    lines += ["", f"Стоимость: ${total:.4f} (извлечение ${ex:.4f}, судья ${total - ex:.4f}).", ""]

    lines.append("## Сопоставления судьи (для выборочной проверки)\n")
    for r in results:
        variant = r.get("variant", "main")
        lines.append(f"### {r['case']} r{r['rep']}" + ("" if variant == "main" else f" (эталон: {variant})") + "\n")
        for n in r["graph"]["nodes"]:
            et = f"/{n['evidence_type']}" if n.get("evidence_type") else ""
            lines.append(f"- {n['id']} `{n['kind']}{et}` {n['text']} → **{r['matching'].get(n['id']) or '—'}**")
        lines.append("")
    md = "\n".join(lines)
    (out_dir / "report.md").write_text(md, encoding="utf-8")
    return md


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="*", help="substrings of case ids; empty = all")
    ap.add_argument("--reps", type=int, default=2)
    args = ap.parse_args()
    if "haiku" not in MODEL:
        raise SystemExit(f"ARGMAP_MODEL={MODEL}: по договорённости eval гоняем только на claude-haiku-5-5")

    all_cases = sorted(p.stem for p in (EVAL_DIR / "reference").glob("*.json"))
    cases = [c for c in all_cases if not args.cases or any(a in c for a in args.cases)]
    out_dir = EVAL_DIR / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True)
    print(f"model {MODEL}, judge {JUDGE_MODEL}: {len(cases)} texts x {args.reps} reps = "
          f"{2 * len(cases) * args.reps} API calls -> {out_dir}")

    client = anthropic.Anthropic()
    results = []
    for case in cases:
        for rep in range(1, args.reps + 1):
            r = run_case(case, rep, client, out_dir)
            m = r["metrics"]
            print(f"  {case} r{rep}: recall {fmt(m['node_recall'])}, precision {fmt(m['node_precision'])}, "
                  f"edge F1 {fmt(m['edge_f1'])}, {r['seconds']}s")
            results.append(r)
    print(report(results, out_dir).split("## Сопоставления")[0])


if __name__ == "__main__":
    main()
