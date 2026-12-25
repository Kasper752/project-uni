"""Text -> argument graph via Claude structured outputs.

The LLM only extracts structure. Scoring is done by deterministic code in scoring.py.
"""

import os
import re

import anthropic
import pydantic

from .models import ArgumentGraph
from .scoring import clean_graph

MODEL = os.getenv("ARGMAP_MODEL", "claude-opus-5-5")
# A graph with several nodes and no valid edges is a known glitch (seen 1 time in 44 eval runs on Haiku):
# the answer is useless, the score drops to 0. One more attempt is cheap and usually fixes it.
MAX_ATTEMPTS = 2

SYSTEM_PROMPT = """\
Ты разбираешь сырые заметки (спор, черновик требований, список идей) в граф аргументов.
Не переписывай и не улучшай мысль автора: извлекай только то, что есть в тексте.

Типы узлов:
- thesis — главный вывод, к которому ведёт текст. Ровно один.
- claim — промежуточное утверждение, которое поддерживает тезис или другое утверждение.
- evidence — факт, цифра, пример, ссылка на эксперта. Укажи evidence_type:
  data (статистика, измерения), expert (мнение специалиста, источник), example (конкретный случай),
  logic (логический вывод), analogy (сравнение), anecdote (личный опыт, «я слышал»).
  Уточнения: случай из жизни автора, знакомых, «у нас в группе» — anecdote, даже если в нём есть цифры.
  Пример из другой страны, города или ситуации, перенесённый на нашу, — analogy.
  data — только измерения или статистика, применимые к самому предмету спора.
  Не путай: доказательство — то, что можно проверить; утверждение без проверяемого факта — claim.
  Ссылка на книгу, исследование или случай — один узел evidence целиком, а не пересказ по шагам.
  Перечисление или общее описание без конкретного факта — не доказательство.
  У каждого evidence обязательно укажи evidence_type.
- counter — возражение против тезиса или утверждения.
- rebuttal — ответ на возражение.

Связи (source -> target):
- supports: от доказательства/довода к тому, что он подкрепляет. Тезис почти никогда не источник supports.
- attacks: от возражения к утверждению, и от ответа (rebuttal) к возражению.

Правила:
- Одна мысль — один узел. Утверждение вместе с его пояснением или следствием из той же фразы — один узел,
  не дроби его. Новый узел нужен, только если у мысли своя роль в споре или её можно отдельно оспорить.
- Если мысль повторяется (другими словами или другим участником), это всё равно один узел.
- id в виде n1, n2, ...
- Текст узла — короткая формулировка (до 25 слов) на языке заметок.
- source_quote — короткий дословный фрагмент заметок, откуда взят узел.
- Если связь неочевидна, не добавляй её. Не выдумывай доказательства, которых нет в тексте:
  слабые места графа — это ценная информация, их не надо закрывать.
- Мета-комментарии («надо подумать», «todo»), организационные договорённости и условия плана действий
  («если не выйдет — свернём», «запишите») пропускай: это не доводы.
"""


def extract_graph(text: str, client: anthropic.Anthropic | None = None) -> ArgumentGraph:
    return extract_graph_with_usage(text, client)[0]


def extract_graph_with_usage(text: str, client: anthropic.Anthropic | None = None):
    """Same as extract_graph, plus API usage summed over all attempts (the eval needs it to report cost)."""
    client = client or anthropic.Anthropic(timeout=120)  # the default 10 minutes would hold a server thread
    usage = None
    for _ in range(MAX_ATTEMPTS):
        graph, attempt_usage = _extract_once(text, client)
        usage = attempt_usage if usage is None else usage.model_copy(update={
            "input_tokens": usage.input_tokens + attempt_usage.input_tokens,
            "output_tokens": usage.output_tokens + attempt_usage.output_tokens,
        })
        if not _lost_edges(graph):
            break
    # If every attempt came back without edges, return the last graph as is: find_issues will show
    # that nothing is connected, which is more honest than an error.
    return graph, usage


def _lost_edges(graph: ArgumentGraph) -> bool:
    """Several nodes but no usable edge (none at all, or all pointing to unknown ids)."""
    return len(graph.nodes) >= 2 and not clean_graph(graph).edges


def _as_data(text: str) -> str:
    """Notes must not close the <notes> block themselves and pose as instructions (prompt injection)."""
    return re.sub(r"<\s*(/?)\s*notes\s*>", r"[\1notes]", text, flags=re.IGNORECASE)


def _extract_once(text: str, client: anthropic.Anthropic):
    # Server-side fallback: if the main model declines, the API retries on a fallback model.
    # Haiku has no server-side fallback, so the parameter is sent only for Opus / Sonnet.
    fallback = {} if "haiku" in MODEL else {"fallbacks": "default"}
    try:
        response = client.beta.messages.parse(
            model=MODEL,
            betas=["server-side-fallback-2026-07-01"],
            **fallback,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": f"<notes>\n{_as_data(text)}\n</notes>"}],
            output_format=ArgumentGraph,
        )
    except pydantic.ValidationError as e:
        # The SDK validates the answer against the schema while parsing: a reply cut off at max_tokens
        # or not matching the schema raises here (it used to surface as HTTP 500).
        raise ExtractionError("Модель вернула неполный или некорректный граф. Попробуйте ещё раз.") from e
    if response.stop_reason == "refusal":
        raise ExtractionError("Модель отказалась обрабатывать этот текст.")
    if response.parsed_output is None:
        raise ExtractionError(f"Модель не вернула граф (stop_reason={response.stop_reason}).")
    return response.parsed_output, response.usage


class ExtractionError(RuntimeError):
    pass
