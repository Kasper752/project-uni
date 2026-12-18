"""Run every samples/*.txt through the real LLM and print graph, score and issues.

Usage (from backend/): ARGMAP_MODEL=claude-haiku-5-5 .venv/bin/python -m scripts.run_samples
Each run costs real API tokens.
"""

import json
import sys
import time
from pathlib import Path

from app.extractor import MODEL, extract_graph
from app.scoring import clean_graph, find_issues, score_graph

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
OUT = SAMPLES / "out"


def main() -> None:
    files = sorted(SAMPLES.glob("*.txt"))
    if len(sys.argv) > 1:
        files = [f for f in files if any(a in f.name for a in sys.argv[1:])]
    OUT.mkdir(exist_ok=True)
    print(f"model: {MODEL}")
    for f in files:
        t0 = time.time()
        graph = clean_graph(extract_graph(f.read_text(encoding="utf-8")))
        score, issues = score_graph(graph), find_issues(graph)
        print(f"\n=== {f.name}  ({time.time() - t0:.1f}s)  score {score.overall}/100")
        for n in graph.nodes:
            et = f" [{n.evidence_type}]" if n.evidence_type else ""
            print(f"  {n.id:4} {n.kind:9}{et:11} {n.text}")
        for e in graph.edges:
            print(f"  {e.source} --{e.kind}--> {e.target}")
        for i in issues:
            print(f"  ! {i.severity:6} {i.node_id or '-':4} {i.message}")
        (OUT / f"{f.stem}.json").write_text(
            json.dumps({"graph": graph.model_dump(), "score": score.model_dump()}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
