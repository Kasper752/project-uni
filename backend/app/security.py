"""Protection of the HTTP API: request size, paid-call rate limit, invalid Unicode."""

import time
from collections import deque
from threading import Lock

MAX_BODY_BYTES = 1_000_000  # the largest allowed graph (300 nodes, 3000 edges) fits with a margin


class BodySizeLimit:
    """ASGI middleware: 413 for a body over the limit, also when Content-Length is absent or false."""

    def __init__(self, app, max_bytes: int = MAX_BODY_BYTES):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] != "http.request":  # client disconnected
                return
            size += len(message.get("body", b""))
            if size > self.max_bytes:
                body = '{"detail":"Слишком большой запрос."}'.encode()
                await send({"type": "http.response.start", "status": 413, "headers": [
                    (b"content-type", b"application/json"), (b"connection", b"close"),
                    (b"content-length", str(len(body)).encode())]})
                await send({"type": "http.response.body", "body": body})
                return
            chunks.append(message.get("body", b""))
            if not message.get("more_body"):
                break
        pending = [{"type": "http.request", "body": b"".join(chunks), "more_body": False}]

        async def replay():
            return pending.pop() if pending else await receive()

        await self.app(scope, replay, send)


class SecurityHeaders:
    """ASGI middleware: the page may load only its own scripts and cannot be framed by other sites."""

    HEADERS = [
        (b"content-security-policy",
         b"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; "
         b"base-uri 'none'; form-action 'self'; frame-ancestors 'none'"),
        (b"x-content-type-options", b"nosniff"),
        (b"referrer-policy", b"no-referrer"),
    ]

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def send_with_headers(message):
            # /docs (local runs only) loads its scripts from a CDN, so the policy would break it.
            if message["type"] == "http.response.start" and scope["path"] not in ("/docs", "/redoc"):
                message = {**message, "headers": [*message.get("headers", []), *self.HEADERS]}
            await send(message)

        await self.app(scope, receive, send_with_headers if scope["type"] == "http" else send)


class RateLimit:
    """Sliding window shared by all clients: it protects the API budget, not a single user."""

    def __init__(self, limit: int, window: float = 60.0):
        self.limit = limit
        self.window = window
        self.calls: deque[float] = deque()
        self.lock = Lock()

    def allow(self) -> bool:
        now = time.monotonic()
        with self.lock:
            while self.calls and now - self.calls[0] >= self.window:
                self.calls.popleft()
            if len(self.calls) >= self.limit:
                return False
            self.calls.append(now)
            return True


def is_valid_unicode(text: str) -> bool:
    """A lone surrogate is legal in JSON ("\\ud800") but cannot be encoded back to UTF-8."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True
