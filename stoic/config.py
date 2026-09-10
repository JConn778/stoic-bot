"""Runtime configuration, read from the environment with conservative defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CORPUS_PATH = REPO_ROOT / "data" / "corpus.sqlite3"

# Deliberately OUTSIDE the project directory. The corpus is a build artifact —
# `make clean` deletes it and `make setup` rebuilds it in a second. The journal
# is the one thing here that cannot be regenerated, and replacing the project
# folder is a normal way to update, so anything kept inside it would be lost
# every time.
DEFAULT_JOURNAL_PATH = Path.home() / ".stoic-bot" / "journal.sqlite3"

# Provider identifiers. "local" is the friendly name for anything speaking the
# OpenAI chat-completions dialect: Ollama, LM Studio, llama.cpp's server, and
# hosted services like OpenRouter or Groq all expose the same shape.
ANTHROPIC = "anthropic"
LOCAL = "local"
_LOCAL_ALIASES = {"local", "ollama", "openai", "openai-compatible", "lmstudio", "llamacpp"}

DEFAULT_LOCAL_BASE_URL = "http://localhost:11434/v1"
DEFAULT_LOCAL_MODEL = "llama3.1:8b"
DEFAULT_ANTHROPIC_MODEL = "claude-opus-5"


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
    # Where what you brought and what came back is kept. None disables it.
    journal_path: Path | None
    # The whisper model used to hear you, or None to keep the microphone
    # off. Absent or unloadable means the same thing: no microphone.
    whisper_model: str | None

    # Which backend answers, and how to reach it.
    provider: str
    model: str
    base_url: str
    api_key: str | None
    request_timeout: int

    host: str
    port: int

    # Retrieval tuning.
    passages_per_query: int
    council_passages_per_voice: int
    relevance_floor: float

    # How many times a failed answer is sent back with its faults named before
    # it is withheld. Smaller models need more chances; the verifier is what
    # makes those chances safe.
    repair_attempts: int

    # Council voices generated at once. A local model served by one process
    # gains nothing from parallelism and may thrash, so it speaks in turn.
    max_parallel_voices: int

    # Set only when this is reachable by more than just the person at the
    # keyboard - a LAN, or the open internet. None (the default) means what
    # it always used to: anyone who can reach the port is trusted, because
    # only one person ever could.
    password: str | None = None

    @property
    def is_local(self) -> bool:
        return self.provider == LOCAL

    @property
    def backend_label(self) -> str:
        """What to show a user who asks what is answering them."""
        if self.provider == ANTHROPIC:
            return self.model
        host = self.base_url.split("//")[-1].split("/")[0]
        return f"{self.model} · {host}"


def _resolve_provider() -> str:
    """Pick the backend: an explicit choice, else whatever is configured."""
    raw = (os.environ.get("STOIC_PROVIDER") or "").strip().lower()
    if raw:
        if raw in _LOCAL_ALIASES:
            return LOCAL
        if raw == ANTHROPIC:
            return ANTHROPIC
        raise ValueError(
            f"Unknown STOIC_PROVIDER {raw!r}. Use 'local' (Ollama, LM Studio, or any "
            "OpenAI-compatible endpoint) or 'anthropic'."
        )
    # No explicit choice: an Anthropic key means they meant Anthropic — unless
    # ANTHROPIC_BASE_URL points at this machine. The common recipe for running
    # other tools against a local model sets ANTHROPIC_BASE_URL=localhost:11434
    # together with a placeholder ANTHROPIC_AUTH_TOKEN=ollama. Those are not
    # Anthropic credentials, and reading them as such sends someone to debug an
    # Anthropic connection they never asked for.
    if _points_at_this_machine(os.environ.get("ANTHROPIC_BASE_URL", "")):
        return LOCAL
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return ANTHROPIC
    return LOCAL


def _points_at_this_machine(url: str) -> bool:
    host = url.split("//")[-1].split("/")[0].lower()
    return host.startswith(("localhost", "127.0.0.1", "0.0.0.0", "[::1]", "host.docker.internal"))


def _whisper_model() -> str | None:
    """Which whisper model transcribes speech, if any.

    Default `base.en`: about 150MB, accurate enough for someone describing
    their week, and fast on a laptop. `tiny.en` is quicker and noticeably
    worse; `small.en` is better and roughly three times the work.
    """
    setting = (os.environ.get("STOIC_LISTEN") or "").strip().lower()
    if setting in {"off", "0", "no", "false"}:
        return None
    return os.environ.get("STOIC_WHISPER_MODEL", "base.en").strip() or None


def _journal_path() -> Path | None:
    """Where to keep the journal, or None to keep none.

    STOIC_JOURNAL=off turns it off; STOIC_JOURNAL_PATH moves it.
    """
    if (os.environ.get("STOIC_JOURNAL") or "").strip().lower() in {"off", "0", "no", "false"}:
        return None
    return Path(
        os.environ.get("STOIC_JOURNAL_PATH", str(DEFAULT_JOURNAL_PATH))
    ).expanduser()


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ[name])
    except (KeyError, ValueError):
        return default


def load_settings() -> Settings:
    _load_dotenv()
    provider = _resolve_provider()
    local = provider == LOCAL

    return Settings(
        corpus_path=Path(
            os.environ.get("STOIC_CORPUS_PATH", str(DEFAULT_CORPUS_PATH))
        ).expanduser(),
        journal_path=_journal_path(),
        whisper_model=_whisper_model(),
        provider=provider,
        model=os.environ.get(
            "STOIC_MODEL", DEFAULT_LOCAL_MODEL if local else DEFAULT_ANTHROPIC_MODEL
        ),
        base_url=os.environ.get("STOIC_BASE_URL", DEFAULT_LOCAL_BASE_URL).rstrip("/"),
        # ANTHROPIC_API_KEY is only ever a fallback for the Anthropic backend.
        # Falling back to it on the local backend would send an Anthropic
        # credential to whatever STOIC_BASE_URL names — your own Ollama, or a
        # third-party free tier. A key belongs only to the service it is for.
        api_key=(
            os.environ.get("STOIC_API_KEY")
            or (os.environ.get("ANTHROPIC_API_KEY") if not local else None)
        ),
        # Local models on modest hardware are slow; a council turn should not
        # time out halfway through.
        request_timeout=_int_env("STOIC_TIMEOUT", 300 if local else 120),
        host=os.environ.get("STOIC_HOST", "127.0.0.1"),
        port=_int_env("STOIC_PORT", 8000),
        password=(os.environ.get("STOIC_PASSWORD") or "").strip() or None,
        passages_per_query=_int_env("STOIC_PASSAGES", 14 if not local else 8),
        council_passages_per_voice=_int_env("STOIC_COUNCIL_PASSAGES", 8 if not local else 5),
        relevance_floor=float(os.environ.get("STOIC_RELEVANCE_FLOOR", "0.35")),
        repair_attempts=_int_env("STOIC_REPAIR_ATTEMPTS", 2 if local else 1),
        max_parallel_voices=_int_env("STOIC_PARALLEL_VOICES", 1 if local else 3),
    )
