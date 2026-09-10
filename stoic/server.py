"""HTTP surface: a small FastAPI app serving the chat UI and the ask endpoint."""

from __future__ import annotations

import base64
import json
import queue
import secrets
import threading
from typing import Optional

try:
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.responses import FileResponse, Response, StreamingResponse
    from fastapi.staticfiles import StaticFiles
    from pydantic import BaseModel, Field
except ModuleNotFoundError as exc:  # pragma: no cover - a setup path, not logic
    # Only the web interface needs these. The corpus, the terminal client and
    # `stoic check` are pure standard library, so someone can get all the way
    # to a working, verified model and only meet this at `make serve` — where
    # a bare ModuleNotFoundError reads as a broken project rather than a
    # missing optional dependency.
    import sys

    sys.exit(
        f"\nThe web interface needs a package that is not installed ({exc.name}).\n"
        "Everything else — the corpus, `stoic ask`, `stoic check` — works without it.\n\n"
        "Install into a throwaway virtual environment, which touches nothing else\n"
        "on your system and can be deleted afterwards:\n\n"
        "    python3 -m venv .venv\n"
        "    source .venv/bin/activate\n"
        '    pip install fastapi "uvicorn[standard]"\n'
        "    make serve\n\n"
        "To undo it entirely: deactivate, then  rm -rf .venv\n"
    )

from stoic import __version__, catalog, challenges, listen
from stoic.config import REPO_ROOT, load_settings
from stoic.corpus import CorpusStore, CorpusUnavailable
from stoic.engine import Answer, StoicEngine, Turn

WEB_DIR = REPO_ROOT / "web"

app = FastAPI(title="Stoic-bot", docs_url=None, redoc_url=None)

_settings = load_settings()


@app.middleware("http")
async def _require_password(request: Request, call_next):
    """Gate every request behind STOIC_PASSWORD, when one is set.

    Off by default: unset, this is exactly the trust model the rest of the
    app assumes - one person, reachable only by them. Setting a password is
    what you do the moment that stops being true, whether that is a phone on
    the same network or a host on the open internet. HTTP Basic rather than
    a login page, so the browser's own credential prompt and storage do the
    work; the username is not checked at all, only the password.
    """
    if not _settings.password:
        return await call_next(request)
    header = request.headers.get("authorization", "")
    supplied = ""
    if header.startswith("Basic "):
        try:
            decoded = base64.b64decode(header[6:]).decode("utf-8")
            _, _, supplied = decoded.partition(":")
        except Exception:  # noqa: BLE001 - malformed header, treat as no credentials
            supplied = ""
    if secrets.compare_digest(supplied, _settings.password):
        return await call_next(request)
    return Response(
        status_code=401,
        headers={"WWW-Authenticate": 'Basic realm="Stoic-bot"'},
    )
_store: CorpusStore | None = None
_engine: StoicEngine | None = None
_startup_error: str | None = None
# Loaded once. None whenever speech cannot be transcribed here - no library, no
# model on disk, or a model that would not load - and then no microphone is
# offered rather than one that fails when pressed.
_transcriber = None
# whisper.cpp holds one state per model; concurrent transcribes on the same
# handle are not safe. Requests are short and rare, so a lock is enough.
_ears = threading.Lock()


def _boot() -> None:
    global _store, _engine, _startup_error, _transcriber
    _transcriber = listen.open_transcriber(_settings.whisper_model)
    try:
        _store = CorpusStore.open(_settings.corpus_path)
    except CorpusUnavailable as exc:
        _startup_error = str(exc)
        return
    try:
        _engine = StoicEngine(_store, _settings)
    except Exception as exc:  # noqa: BLE001 - shown in the UI as a setup hint
        if _settings.provider == "anthropic":
            _startup_error = (
                f"No Anthropic credentials found ({exc}). Add ANTHROPIC_API_KEY to "
                ".env, run `ant auth login`, or set STOIC_PROVIDER=local to run a "
                "free model on this machine."
            )
        else:
            _startup_error = f"Could not set up the model backend: {exc}"


_boot()


class ChallengeReplyRequest(BaseModel):
    challenge: str = Field(min_length=1, max_length=8000)
    answer: str = Field(min_length=1, max_length=8000)
    form_id: str = Field(default="inventory", max_length=40)
    # Optional[str] rather than `str | None`, deliberately. `from __future__
    # import annotations` turns annotations into strings, and Pydantic evaluates
    # those strings at runtime — where `str | None` raises on Python 3.9, the
    # version macOS ships. Every other module here is annotation-only and so
    # runs fine on 3.9; this one line was the whole difference between the web
    # interface starting and not.
    theme: Optional[str] = Field(default=None, max_length=40)
    press_count: int = Field(default=0, ge=0, le=10)
    # The exchange so far. Without it the model has no record of what was just
    # said, which is how it came to tell someone they had said nothing about
    # Stoicism immediately after they wrote three paragraphs about it.
    history: list[dict] = Field(default_factory=list)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=8000)
    mode: str = Field(default="counsel", pattern="^(counsel|council)$")
    history: list[dict] = Field(default_factory=list)


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


@app.get("/api/corpus")
def corpus_info() -> dict:
    if _store is None:
        return {"ready": False, "error": _startup_error}
    stats = _store.stats()
    works = []
    for work_id, count in sorted(stats.items()):
        work = catalog.work(work_id)
        works.append(
            {
                "id": work_id,
                "title": work.title,
                "author": catalog.author(work.author_id).name,
                "translator": work.translator,
                "year": work.translation_year,
                "license": work.license,
                "passages": count,
            }
        )
    return {
        "ready": _engine is not None,
        "error": _startup_error,
        "version": __version__,
        "model": _settings.model,
        "provider": _settings.provider,
        "backend": _settings.backend_label,
        "total": _store.count(),
        "built_at": _store.get_meta("built_at"),
        "works": works,
        # So the interface can offer a microphone only when there is something
        # behind it. Reported, never assumed.
        "listening": _transcriber is not None,
    }


@app.get("/api/context/{passage_id:path}")
def passage_context(passage_id: str) -> dict:
    """Every chunk of the canonical section a citation belongs to."""
    if _store is None:
        raise HTTPException(503, _startup_error or "corpus unavailable")
    passage = _store.get(passage_id)
    if passage is None:
        raise HTTPException(404, "no such passage")
    parts = _store.locus_passages(passage.work_id, passage.locus)
    return {
        "reference": passage.reference,
        "author": passage.author_name,
        "source_url": passage.source_url,
        "translator": passage.translator,
        "translation_year": passage.translation_year,
        "text": " ".join(p.text for p in parts) if parts else passage.text,
    }


@app.get("/api/gloss/{passage_id:path}")
def passage_gloss(passage_id: str) -> dict:
    """A plain-English restatement of one passage. Best-effort, like the
    journal and the microphone: a model call that can fail in several
    ordinary ways (no engine, no backend, every attempt drifted into
    interpretation), and none of them is an error the reader needs to see -
    `gloss: null` just means the reading aid is not offered this time."""
    if _engine is None:
        return {"gloss": None}
    return {"gloss": _engine.gloss(passage_id)}


@app.post("/api/ask")
def ask(request: AskRequest) -> StreamingResponse:
    if _engine is None:
        def error_stream():
            yield _sse({"type": "error", "message": _startup_error or "not ready"})
        return StreamingResponse(error_stream(), media_type="text/event-stream")

    engine = _engine
    history = [
        Turn(role=t.get("role", "user"), content=str(t.get("content", "")))
        for t in request.history
        if t.get("role") in {"user", "assistant"} and t.get("content")
    ][-8:]

    def stream():
        try:
            if request.mode == "counsel":
                yield _sse({"type": "status", "message": "Searching the texts"})
                # Paragraphs are pushed onto a queue by the engine's callback
                # and drained here, so each one reaches the browser the moment
                # it has passed checking rather than at the end of the answer.
                pieces: queue.Queue = queue.Queue()
                box: dict = {}

                def run_counsel() -> None:
                    try:
                        box["answer"] = engine.counsel(
                            request.question,
                            history,
                            on_paragraph=lambda text, cites: pieces.put((text, cites)),
                        )
                    except Exception as exc:  # noqa: BLE001 - reported to client
                        box["error"] = str(exc)
                    finally:
                        pieces.put(None)

                worker = threading.Thread(target=run_counsel, daemon=True)
                worker.start()
                streamed = False
                while True:
                    piece = pieces.get()
                    if piece is None:
                        break
                    text, cites = piece
                    streamed = True
                    yield _sse({
                        "type": "paragraph",
                        "speaker": "Stoic counsel",
                        "speaker_id": "counsel",
                        "text": text,
                        "citations": cites,
                    })
                worker.join()
                if "error" in box:
                    yield _sse({"type": "error", "message": box["error"]})
                else:
                    answer = box["answer"]
                    # Either the closing metadata for what was already sent, or
                    # the whole answer when it never streamed.
                    yield _sse({
                        "type": "answered" if streamed else "voice",
                        **answer.as_dict(),
                    })
            else:
                yield _sse({"type": "status", "message": "Convening the room"})
                events: queue.Queue = queue.Queue()

                def on_voice(answer: Answer) -> None:
                    events.put(("voice", answer))

                result_box: dict = {}

                def run() -> None:
                    try:
                        result_box["result"] = engine.council(
                            request.question, history, on_voice=on_voice
                        )
                    except Exception as exc:  # noqa: BLE001 - reported to client
                        result_box["error"] = str(exc)
                    finally:
                        events.put(("done", None))

                worker = threading.Thread(target=run, daemon=True)
                worker.start()
                while True:
                    kind, payload = events.get()
                    if kind == "done":
                        break
                    yield _sse({"type": "voice", **payload.as_dict()})
                worker.join()

                if "error" in result_box:
                    yield _sse({"type": "error", "message": result_box["error"]})
                else:
                    result = result_box.get("result")
                    if result and result.synthesis:
                        yield _sse({"type": "synthesis", **result.synthesis.as_dict()})
            yield _sse({"type": "done"})
        except Exception as exc:  # noqa: BLE001 - surfaced in the UI
            yield _sse({"type": "error", "message": str(exc)})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _single_answer_stream(produce):
    """Wrap a one-answer call in the same SSE shape the chat endpoint uses, so
    the client's status, cancel and elapsed handling apply here too."""

    def stream():
        try:
            yield _sse({"type": "status", "message": "Searching the texts"})
            payload = produce()
            yield _sse({"type": "voice", **payload})
        except Exception as exc:  # noqa: BLE001 - surfaced in the UI
            yield _sse({"type": "error", "message": str(exc)})
        yield _sse({"type": "done"})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/challenge")
def challenge() -> StreamingResponse:
    """The day's challenge. Stable for the date, different tomorrow."""
    if _engine is None:
        def error_stream():
            yield _sse({"type": "error", "message": _startup_error or "not ready"})
        return StreamingResponse(error_stream(), media_type="text/event-stream")

    engine = _engine
    form, theme, _ = challenges.for_date()

    def produce() -> dict:
        answer = engine.daily_challenge()
        return {**answer.as_dict(), "form_id": form.id, "theme": theme, "pressed": False}

    return _single_answer_stream(produce)


@app.post("/api/challenge/reply")
def challenge_reply(request: ChallengeReplyRequest) -> StreamingResponse:
    if _engine is None:
        def error_stream():
            yield _sse({"type": "error", "message": _startup_error or "not ready"})
        return StreamingResponse(error_stream(), media_type="text/event-stream")

    engine = _engine

    def produce() -> dict:
        history = [
            Turn(role=h.get("role", "user"), content=str(h.get("content", "")))
            for h in request.history
            if h.get("role") in {"user", "assistant"} and h.get("content")
        ][-8:]
        answer, pressed = engine.answer_challenge(
            request.challenge,
            request.answer,
            form_id=request.form_id,
            theme=request.theme,
            press_count=request.press_count,
            history=history,
        )
        # Three outcomes, not two. `pressed=False` used to mean "the challenge
        # is finished", but a clarification is also not a press, and closing
        # the challenge because someone asked what it meant is precisely
        # backwards. Derived from the same helper the engine branches on, so
        # the two cannot disagree about what a reply was.
        clarified = challenges.is_clarifying_question(request.answer)
        return {
            **answer.as_dict(),
            "pressed": pressed,
            "clarified": clarified,
            "presses_left": max(0, challenges.MAX_PRESSES - request.press_count - int(pressed)),
        }

    return _single_answer_stream(produce)


@app.post("/api/listen")
async def listen_endpoint(request: Request) -> dict:
    """Transcribe a spoken turn. Audio in, text out, nothing stored.

    The body is 16 kHz mono 16-bit WAV. The browser does its own decoding and
    resampling - it already contains a decoder for the format it chose to
    record in - which is what keeps ffmpeg and every audio codec out of this
    project entirely.
    """
    if _transcriber is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "No speech model is loaded. Run `make whisper` to fetch one, "
                "or set STOIC_LISTEN=off to hide the microphone."
            ),
        )
    audio = await request.body()
    if not audio:
        raise HTTPException(status_code=400, detail="No audio was sent.")
    if len(audio) > listen.MAX_SECONDS * listen.SAMPLE_RATE * 2 + 1024:
        raise HTTPException(status_code=413, detail="That recording is too long.")
    try:
        # One at a time: the model holds state across a call.
        with _ears:
            heard = _transcriber.hear(audio)
    except listen.AudioUnusable as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - surfaced in the UI
        raise HTTPException(status_code=500, detail=f"Could not transcribe: {exc}") from exc
    return {"text": heard.text, "seconds": round(heard.seconds, 2)}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


if WEB_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


def main() -> None:
    import uvicorn

    if _startup_error:
        print(f"warning: {_startup_error}")
    print(f"Stoic-bot on http://{_settings.host}:{_settings.port}")
    uvicorn.run(app, host=_settings.host, port=_settings.port, log_level="warning")


if __name__ == "__main__":
    main()
