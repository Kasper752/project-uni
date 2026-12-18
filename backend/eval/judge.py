"""LLM judge: matches model nodes to reference nodes by meaning. It does NOT grade anything.

Node kinds and evidence types are hidden from the judge on purpose, so it cannot be biased by them:
those are compared later by plain code in metrics.py.
"""

import json

import anthropic
from pydantic import BaseModel

JUDGE_MODEL = "claude-sonnet-5-5"

JUDGE_PROMPT = """\
Тебе дан исходный текст и два списка фрагментов аргументации, извлечённых из него:
REFERENCE (эталон) и MODEL (ответ проверяемой модели). Сопоставь каждый узел MODEL с узлом REFERENCE,
который выражает ту же мысль из того же места текста. Ориентируйся на смысл и цитату, а не на формулировку.

Правила:
- Каждый узел MODEL — ровно одна запись в ответе: ref_id или null, если подходящего узла нет.
- Каждый узел REFERENCE можно использовать не больше одного раза.
- Если модель повторила одну мысль в двух узлах, сопоставь только лучший, остальные — null.
- Если узел MODEL склеил две мысли эталона, выбери ту, что в нём главная.
- Не оценивай правильность и не исправляй ничего: только сопоставление.
"""


class Pair(BaseModel):
    model_id: str
    ref_id: str | None


class Matching(BaseModel):
    pairs: list[Pair]


def _nodes_for_judge(nodes: list[dict]) -> str:
    return json.dumps([{"id": n["id"], "text": n["text"], "quote": n.get("source_quote")} for n in nodes],
                      ensure_ascii=False, indent=1)


def match_nodes(text: str, ref_nodes: list[dict], model_nodes: list[dict],
                client: anthropic.Anthropic | None = None):
    """Returns (matching: model_id -> ref_id | None, usage)."""
    client = client or anthropic.Anthropic()
    user = (f"<text>\n{text}\n</text>\n\n<reference>\n{_nodes_for_judge(ref_nodes)}\n</reference>\n\n"
            f"<model>\n{_nodes_for_judge(model_nodes)}\n</model>")
    response = client.beta.messages.parse(
        model=JUDGE_MODEL,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        max_tokens=16000,
        system=JUDGE_PROMPT,
        messages=[{"role": "user", "content": user}],
        output_format=Matching,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"judge returned no matching (stop_reason={response.stop_reason})")
    model_ids = {n["id"] for n in model_nodes}
    matching = {p.model_id: p.ref_id for p in response.parsed_output.pairs if p.model_id in model_ids}
    for mid in model_ids - matching.keys():  # the judge skipped a node: count it as unmatched
        matching[mid] = None
    return matching, response.usage
