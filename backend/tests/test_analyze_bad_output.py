"""Regression: a malformed model answer must give a clean 422, not 500.

Uses the real Anthropic SDK with a mocked HTTP transport, so the SDK's own parsing runs and nothing is sent.
"""

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

from app import extractor
from app.main import app

client = TestClient(app, raise_server_exceptions=False)
REAL_ANTHROPIC = anthropic.Anthropic  # the test patches anthropic.Anthropic itself


def fake_anthropic(text: str, stop_reason: str):
    def handler(request):
        return httpx2.Response(200, json={
            "id": "msg_test", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
            "content": [{"type": "text", "text": text}], "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 5},
        })
    http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler))
    return lambda *a, **kw: REAL_ANTHROPIC(api_key="test", http_client=http, max_retries=0)


@pytest.mark.parametrize("text, stop_reason", [
    ('{"nodes": [{"id": "n1", "kind": "thes', "max_tokens"),                              # cut off mid-answer
    ('{"nodes": [{"id": "n1", "kind": "banana", "text": "x"}], "edges": []}', "end_turn"),  # wrong enum
    ('{"nodes": [{"id": "n1"}]}', "end_turn"),                                              # missing fields
    ("Извините, не могу.", "end_turn"),                                                     # not JSON at all
], ids=["truncated", "bad_enum", "missing_fields", "not_json"])
def test_malformed_model_output_is_422(monkeypatch, text, stop_reason):
    monkeypatch.setattr(extractor.anthropic, "Anthropic", fake_anthropic(text, stop_reason))
    r = client.post("/api/analyze", json={"text": "заметки", "demo": False})
    assert r.status_code == 422
    assert "граф" in r.json()["detail"]


def fake_raw_body(**response_kwargs):
    def handler(request):
        return httpx2.Response(200, **response_kwargs)
    http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler))
    return lambda *a, **kw: REAL_ANTHROPIC(api_key="test", http_client=http, max_retries=0)


@pytest.mark.parametrize("body", [
    {"text": "<html>proxy page</html>", "headers": {"content-type": "text/html"}},
    {"json": None},
    {"json": []},
    {"content": b""},
], ids=["html", "null", "list", "empty"])
def test_non_message_200_body_is_502(monkeypatch, body):
    """A proxy or gateway answering 200 with something that is not a message must not give 500."""
    monkeypatch.setattr(extractor.anthropic, "Anthropic", fake_raw_body(**body))
    r = client.post("/api/analyze", json={"text": "заметки", "demo": False})
    assert r.status_code == 502
