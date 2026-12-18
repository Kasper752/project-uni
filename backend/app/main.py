"""HTTP API: notes -> graph -> score and weak spots."""

import logging

import anthropic
from fastapi import FastAPI, HTTPException

from .demo import DEMO_GRAPH, DEMO_TEXT
from .extractor import ExtractionError, extract_graph
from .models import AnalyzeRequest, AnalyzeResponse, ArgumentGraph
from .scoring import clean_graph, find_issues, score_graph

app = FastAPI(title="ArgMap API")
log = logging.getLogger(__name__)

# Scoring walks the graph recursively, so a long enough chain hits Python's recursion limit
# (a 1000-node chain used to crash /api/score with 500). Real graphs have 5-30 nodes;
# 300 keeps the recursion far below the limit. Edges are capped to bound the work too.
MAX_NODES = 300
MAX_EDGES = 3000


def _evaluate(graph: ArgumentGraph) -> AnalyzeResponse:
    if len(graph.nodes) > MAX_NODES or len(graph.edges) > MAX_EDGES:
        raise HTTPException(status_code=422, detail=(
            f"Граф слишком большой: не больше {MAX_NODES} узлов и {MAX_EDGES} связей."))
    graph = clean_graph(graph)
    return AnalyzeResponse(graph=graph, score=score_graph(graph), issues=find_issues(graph))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/demo-text")
def demo_text() -> dict[str, str]:
    return {"text": DEMO_TEXT}


@app.post("/api/analyze")
def analyze(req: AnalyzeRequest) -> AnalyzeResponse:
    if req.demo:
        return _evaluate(DEMO_GRAPH)
    try:
        graph = extract_graph(req.text)
    except ExtractionError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except anthropic.AuthenticationError as e:
        raise HTTPException(status_code=503, detail="Нет доступа к Claude API: проверьте ключ.") from e
    except anthropic.RateLimitError as e:
        raise HTTPException(status_code=429, detail="Превышен лимит запросов к Claude API.") from e
    except anthropic.APIStatusError as e:
        raise HTTPException(status_code=502, detail=f"Claude API вернул ошибку {e.status_code}.") from e
    except anthropic.APIConnectionError as e:
        raise HTTPException(status_code=502, detail="Не удалось связаться с Claude API.") from e
    except Exception as e:
        # The SDK can fail in other ways on a body that is not a message at all (e.g. a proxy page
        # returned with status 200): AttributeError, TypeError... Logged with traceback, never a bare 500.
        log.exception("unexpected failure while extracting the graph")
        raise HTTPException(status_code=502, detail="Неожиданный ответ от Claude API.") from e
    return _evaluate(graph)


@app.post("/api/score")
def rescore(graph: ArgumentGraph) -> AnalyzeResponse:
    """Re-evaluate a graph the user edited in the UI. No LLM call."""
    return _evaluate(graph)
