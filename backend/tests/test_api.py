from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_demo_analyze():
    r = client.post("/api/analyze", json={"text": "x", "demo": True})
    assert r.status_code == 200
    body = r.json()
    assert len(body["graph"]["nodes"]) == 8
    assert 0 <= body["score"]["overall"] <= 100


def test_rescore_after_edit():
    graph = client.post("/api/analyze", json={"text": "x", "demo": True}).json()["graph"]
    graph["nodes"] = [n for n in graph["nodes"] if n["id"] != "n5"]
    r = client.post("/api/score", json=graph)
    assert r.status_code == 200
    assert all(e["source"] != "n5" for e in r.json()["graph"]["edges"])


def test_rejects_empty_text():
    assert client.post("/api/analyze", json={"text": ""}).status_code == 422


def test_rejects_unknown_node_kind():
    bad = {"nodes": [{"id": "a", "kind": "banana", "text": "?"}], "edges": []}
    assert client.post("/api/score", json=bad).status_code == 422


import pytest


@pytest.mark.parametrize("text", ["   ", "\n\t \n", "\u200b\u200f\u2060", "...!!! ---", "\u3000\u00a0"],
                         ids=["spaces", "whitespace", "zero_width", "punctuation", "unicode_spaces"])
def test_text_without_letters_or_digits_is_rejected_before_llm(monkeypatch, text):
    import app.main
    def no_llm(_):
        raise AssertionError("LLM must not be called")
    monkeypatch.setattr(app.main, "extract_graph", no_llm)
    r = client.post("/api/analyze", json={"text": text, "demo": False})
    assert r.status_code == 422
