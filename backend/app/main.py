"""HTTP API: notes -> graph -> score and weak spots."""

import logging

import anthropic
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import settings
from .demo import DEMO_GRAPH, DEMO_TEXT
from .extractor import ExtractionError, extract_graph
from .models import AnalyzeRequest, AnalyzeResponse, ArgumentGraph
from .scoring import clean_graph, find_issues, score_graph
from .security import BodySizeLimit, RateLimit, SecurityHeaders, is_valid_unicode

# The API schema pages are a development tool: a public server does not show them.
_docs = {"docs_url": None, "redoc_url": None, "openapi_url": None} if settings.PUBLIC else {}
app = FastAPI(title="ArgMap API", **_docs)
log = logging.getLogger(__name__)

# Only local host names by default: a foreign site cannot reach the API through DNS rebinding.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.ALLOWED_HOSTS)
app.add_middleware(BodySizeLimit)
app.add_middleware(SecurityHeaders)

# Every non-demo analysis costs money.
llm_limit = RateLimit(limit=settings.LLM_PER_MINUTE)
llm_daily_limit = RateLimit(limit=settings.LLM_PER_DAY, window=24 * 3600)

# Scoring walks the graph recursively, so a long enough chain hits Python's recursion limit
# (a 1000-node chain used to crash /api/score with 500). Real graphs have 5-30 nodes;
# 300 keeps the recursion far below the limit. Edges are capped to bound the work too.
MAX_NODES = 300
MAX_EDGES = 3000


@app.exception_handler(RequestValidationError)
def invalid_request(_request, exc: RequestValidationError) -> JSONResponse:
    # The default handler echoes the whole input back and crashes if it holds invalid Unicode.
    detail = [{"type": e["type"], "loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


def _evaluate(graph: ArgumentGraph) -> AnalyzeResponse:
    if len(graph.nodes) > MAX_NODES or len(graph.edges) > MAX_EDGES:
        raise HTTPException(status_code=422, detail=(
            f"Граф слишком большой: не больше {MAX_NODES} узлов и {MAX_EDGES} связей."))
    strings = [s for n in graph.nodes for s in (n.id, n.text, n.source_quote or "")]
    if not all(map(is_valid_unicode, strings)):
        raise HTTPException(status_code=422, detail="В графе есть недопустимые символы.")
    graph = clean_graph(graph)
    return AnalyzeResponse(graph=graph, score=score_graph(graph), issues=find_issues(graph))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/config")
def config() -> dict[str, bool]:
    return {"llm": settings.llm_enabled(settings.PUBLIC, settings.ACCESS_CODE),
            "code_required": bool(settings.ACCESS_CODE)}


def _check_paid_access(code: str | None) -> None:
    if not settings.llm_enabled(settings.PUBLIC, settings.ACCESS_CODE):
        raise HTTPException(status_code=403, detail="На этом сервере доступен только демо-режим.")
    if settings.ACCESS_CODE and not settings.code_matches(settings.ACCESS_CODE, code):
        raise HTTPException(status_code=403, detail="Неверный код доступа.")
    if not llm_limit.allow():
        raise HTTPException(status_code=429, detail="Слишком много запросов. Подождите минуту.")
    if not llm_daily_limit.allow():
        raise HTTPException(status_code=429, detail="Дневной лимит анализов исчерпан. Доступен демо-режим.")


@app.get("/api/demo-text")
def demo_text() -> dict[str, str]:
    return {"text": DEMO_TEXT}


@app.post("/api/analyze")
def analyze(req: AnalyzeRequest) -> AnalyzeResponse:
    if req.demo:
        return _evaluate(DEMO_GRAPH)
    _check_paid_access(req.access_code)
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
        if isinstance(e, TypeError) and "authentication method" in str(e):  # SDK found no key at all
            raise HTTPException(status_code=503, detail="Нет доступа к Claude API: проверьте ключ.") from e
        log.exception("unexpected failure while extracting the graph")
        raise HTTPException(status_code=502, detail="Неожиданный ответ от Claude API.") from e
    return _evaluate(graph)


@app.post("/api/score")
def rescore(graph: ArgumentGraph) -> AnalyzeResponse:
    """Re-evaluate a graph the user edited in the UI. No LLM call."""
    return _evaluate(graph)


# The built frontend, so that one process serves the whole site. Mounted last: /api/* goes first.
if settings.STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=settings.STATIC_DIR, html=True), name="site")
