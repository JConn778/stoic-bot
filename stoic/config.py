"""Runtime configuration, read from the environment with conservative defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CORPUS_PATH = REPO_ROOT / "data" / "corpus.sqlite3"


def _load_dotenv() -> None:
    """Populate os.environ from a local .env file, without overriding real env vars."""
    env_file = REPO_ROOT / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class Settings:
    corpus_path: Path
    model: str
    api_key: str | None
    host: str
    port: int

    # Retrieval tuning.
    passages_per_query: int
    council_passages_per_voice: int

    # A turn whose best passage scores below this is treated as "the surviving
    # texts do not speak to this", rather than answered from general knowledge.
    # FTS5 bm25() returns negative numbers where more-negative is a better match,
    # so this is expressed as a floor on the negated score.
    relevance_floor: float


def load_settings() -> Settings:
    _load_dotenv()
    return Settings(
        corpus_path=Path(
            os.environ.get("STOIC_CORPUS_PATH", str(DEFAULT_CORPUS_PATH))
        ).expanduser(),
        model=os.environ.get("STOIC_MODEL", "claude-opus-5"),
        api_key=os.environ.get("ANTHROPIC_API_KEY"),
        host=os.environ.get("STOIC_HOST", "127.0.0.1"),
        port=int(os.environ.get("STOIC_PORT", "8000")),
        passages_per_query=int(os.environ.get("STOIC_PASSAGES", "14")),
        council_passages_per_voice=int(os.environ.get("STOIC_COUNCIL_PASSAGES", "8")),
        relevance_floor=float(os.environ.get("STOIC_RELEVANCE_FLOOR", "0.35")),
    )
