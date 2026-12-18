"""Render eval/reference/*.json into eval/REFERENCE.md for human review.

Run after editing any reference:  .venv/bin/python eval/render_reference.py
"""

import json
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
KIND_RU = {"thesis": "ТЕЗИС", "claim": "довод", "evidence": "доказательство",
           "counter": "возражение", "rebuttal": "ответ"}


def alts(item: dict) -> str:
    parts = []
    if item.get("alt_kinds"):
        parts.append("можно и " + "/".join(item["alt_kinds"]))
    if item.get("alt_evidence_types"):
        parts.append("тип можно " + "/".join(item["alt_evidence_types"]))
    if item.get("alt_targets"):
        parts.append("цель можно " + "/".join(item["alt_targets"]))
    if item.get("optional"):
        parts.append("необязательный")
    return f" _({'; '.join(parts)})_" if parts else ""


def render_tree(ref: dict) -> list[str]:
    nodes = {n["id"]: n for n in ref["nodes"]}
    children: dict[str, list[dict]] = {}
    for e in ref["edges"]:
        children.setdefault(e["target"], []).append(e)
    lines: list[str] = []

    def walk(nid: str, depth: int, edge: dict | None, seen: set[str]):
        n = nodes[nid]
        arrow = "" if edge is None else ("➕ " if edge["kind"] == "supports" else "⚔️ ")
        et = f" [{n['evidence_type']}]" if n["kind"] == "evidence" and n.get("evidence_type") else ""
        extra = alts(n) + (alts(edge) if edge else "")
        lines.append(f"{'    ' * depth}- {arrow}**{nid} {KIND_RU[n['kind']]}**{et}: {n['text']}{extra}  ")
        lines.append(f"{'    ' * depth}  «{n['source_quote']}»" if n["source_quote"] else f"{'    ' * depth}  _(неявный, цитаты нет)_")
        for child in children.get(nid, []):
            if child["source"] not in seen:
                walk(child["source"], depth + 1, child, seen | {child["source"]})

    thesis = next(n["id"] for n in ref["nodes"] if n["kind"] == "thesis")
    walk(thesis, 0, None, {thesis})
    return lines


def main() -> None:
    out = [
        "# Эталонные графы — черновик на проверку\n",
        "➕ = поддерживает узел уровнем выше, ⚔️ = атакует его. Курсивом — что ещё засчитываем как верное.",
        "Правь JSON в `eval/reference/` (или пиши замечания в чат), затем перегенерируй этот файл.\n",
    ]
    for path in sorted((EVAL_DIR / "reference").glob("*.json")):
        ref = json.loads(path.read_text())
        text = (EVAL_DIR / "texts" / f"{path.stem}.txt").read_text().rstrip()
        out += [f"## {path.stem}  ·  {ref['status']}\n", f"> {ref['notes']}\n", "````text", text, "````\n"]
        out += render_tree(ref)
        for v in ref.get("variants", []):
            out += ["", f"**Вариант «{v['name']}»** (засчитывается, если модель ближе к нему): {v['notes']}\n"]
            out += render_tree(v)
        out.append("")
    (EVAL_DIR / "REFERENCE.md").write_text("\n".join(out))


if __name__ == "__main__":
    main()
