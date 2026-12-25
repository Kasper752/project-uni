"""Data model of an argument graph, shared by the extractor, scoring and API."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .security import is_valid_unicode

NodeKind = Literal["thesis", "claim", "evidence", "counter", "rebuttal"]
EdgeKind = Literal["supports", "attacks"]
EvidenceType = Literal["data", "expert", "example", "logic", "analogy", "anecdote"]
Severity = Literal["high", "medium", "low"]


class Node(BaseModel):
    id: str
    kind: NodeKind
    text: str
    evidence_type: EvidenceType | None = None
    source_quote: str | None = Field(
        default=None,
        description="Short verbatim fragment of the original notes this node came from.",
    )


class Edge(BaseModel):
    source: str
    target: str
    kind: EdgeKind


class ArgumentGraph(BaseModel):
    nodes: list[Node]
    edges: list[Edge]


class Issue(BaseModel):
    node_id: str | None
    type: str
    severity: Severity
    message: str


class Score(BaseModel):
    overall: int = Field(ge=0, le=100)
    thesis_strength: int = Field(ge=0, le=100)
    coverage: int = Field(ge=0, le=100)
    responsiveness: int = Field(ge=0, le=100)
    node_strength: dict[str, float]


class AnalyzeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)
    demo: bool = False
    access_code: str | None = Field(default=None, max_length=200)

    @field_validator("text")
    @classmethod
    def has_content(cls, text: str) -> str:
        # Spaces, zero-width characters or bare punctuation would still cost a paid LLM call.
        if not any(ch.isalnum() for ch in text):
            raise ValueError("В заметках нет ни одной буквы или цифры.")
        if not is_valid_unicode(text):
            raise ValueError("В заметках есть недопустимые символы.")
        return text


class AnalyzeResponse(BaseModel):
    graph: ArgumentGraph
    score: Score
    issues: list[Issue]
