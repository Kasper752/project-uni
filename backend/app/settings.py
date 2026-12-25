"""Server settings from environment variables. Defaults suit a local run; docker-compose.yml sets public mode."""

import os
import secrets
from pathlib import Path


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes")


def host_name(address: str) -> str:
    """"https://argmap.ru:443/" -> "argmap.ru": the site address doubles as the allowed Host."""
    return address.strip().split("://")[-1].split("/")[0].split(":")[0].lower()


PUBLIC = _flag("ARGMAP_PUBLIC")
ACCESS_CODE = os.getenv("ARGMAP_ACCESS_CODE", "").strip()
MIN_CODE_LENGTH = 12
ALLOWED_HOSTS = [h for h in map(host_name, os.getenv("ARGMAP_HOSTS", "").split(",")) if h and "*" not in h]
ALLOWED_HOSTS += ["localhost", "127.0.0.1"]
STATIC_DIR = Path(os.getenv("ARGMAP_STATIC", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
LLM_PER_MINUTE = int(os.getenv("ARGMAP_LLM_PER_MINUTE", "20"))
LLM_PER_DAY = int(os.getenv("ARGMAP_LLM_PER_DAY", "200"))


def llm_enabled(public: bool, code: str) -> bool:
    """On a public server the paid mode works only behind a long enough access code (fail closed)."""
    return not public or len(code) >= MIN_CODE_LENGTH


def code_matches(expected: str, given: str | None) -> bool:
    return secrets.compare_digest(expected.encode(), (given or "").encode("utf-8", "replace"))
