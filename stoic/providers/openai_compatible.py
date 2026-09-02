"""Any endpoint speaking the OpenAI chat-completions dialect.

That one dialect covers everything worth running for free: Ollama and LM Studio
on your own machine, llama.cpp's server, and hosted free tiers such as
OpenRouter or Groq. Only the base URL and model name change.

Deliberately written against urllib rather than a vendor SDK — this is one JSON
POST, and the project's whole appeal is that it runs with almost nothing
installed.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Sequence

from stoic.config import Settings
from stoic.providers import ProviderError

MAX_TOKENS = 4000

# Reasoning models emit their scratchpad inline. It must not survive into the
# answer: it would be shown to the reader and would confuse citation checking.
THINK_BLOCK = re.compile(r"<(think|thinking|reasoning)>.*?</\1>", re.DOTALL | re.IGNORECASE)
# A block opened and never closed (hit the token ceiling mid-thought).
UNCLOSED_THINK = re.compile(r"<(think|thinking|reasoning)>.*$", re.DOTALL | re.IGNORECASE)


def strip_reasoning(text: str) -> str:
    text = THINK_BLOCK.sub("", text)
    text = UNCLOSED_THINK.sub("", text)
    return text.strip()


class OpenAICompatibleProvider:
    name = "local"

    def __init__(self, settings: Settings, opener=None):
        self.settings = settings
        # Injectable so tests never touch the network.
        self._open = opener or self._urlopen

    @staticmethod
    def _urlopen(request, timeout):
        return urllib.request.urlopen(request, timeout=timeout)

    def stream(
        self, system: str, messages: Sequence[dict], *, effort: str = "high"
    ):
        """Yield the answer in pieces as the model produces it.

        Same request as `complete` with `stream` turned on, and the same errors
        raised the same way, so a caller can fall back to `complete` without
        having to translate anything.
        """
        request = self._request(system, messages, stream=True)
        try:
            with self._open(request, self.settings.request_timeout) as response:
                for line in response:
                    line = line.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    body = line[5:].strip()
                    if body == "[DONE]":
                        return
                    try:
                        chunk = json.loads(body)
                    except json.JSONDecodeError:
                        # Keep-alives and comments are not fatal; a malformed
                        # chunk is not worth losing a whole answer over.
                        continue
                    for choice in chunk.get("choices") or []:
                        piece = (choice.get("delta") or {}).get("content")
                        if piece:
                            yield piece
        except urllib.error.HTTPError as exc:
            raise ProviderError(self._http_hint(exc)) from exc
        except urllib.error.URLError as exc:
            raise ProviderError(self._offline_hint(exc)) from exc
        except TimeoutError as exc:
            raise ProviderError(
                f"The model at {self.settings.base_url} did not answer within "
                f"{self.settings.request_timeout}s."
            ) from exc

    def _request(self, system: str, messages: Sequence[dict], *, stream: bool):
        payload = {
            "model": self.settings.model,
            "messages": [{"role": "system", "content": system}, *messages],
            # Low but not zero: grounded prose, without the repetition loops
            # small models fall into at 0.
            "temperature": 0.3,
            "max_tokens": MAX_TOKENS,
            "stream": stream,
        }
        headers = {"Content-Type": "application/json"}
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        return urllib.request.Request(
            f"{self.settings.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )

    def complete(
        self, system: str, messages: Sequence[dict], *, effort: str = "high"
    ) -> str:
        request = self._request(system, messages, stream=False)
        try:
            with self._open(request, self.settings.request_timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise ProviderError(self._http_hint(exc)) from exc
        except urllib.error.URLError as exc:
            raise ProviderError(self._offline_hint(exc)) from exc
        except TimeoutError as exc:
            raise ProviderError(
                f"{self.settings.model} did not answer within "
                f"{self.settings.request_timeout}s. Larger models on modest hardware "
                "can need longer — raise STOIC_TIMEOUT, or try a smaller model."
            ) from exc

        return self._extract(body)

    # ------------------------------------------------------------- responses

    def _extract(self, body: dict) -> str:
        choices = body.get("choices") or []
        if not choices:
            error = body.get("error")
            if error:
                message = error.get("message") if isinstance(error, dict) else error
                raise ProviderError(f"{self.settings.model} returned an error: {message}")
            raise ProviderError(
                f"{self.settings.model} returned no completion. "
                "Check that the model name is spelled exactly as the server lists it."
            )
        message = choices[0].get("message") or {}
        text = strip_reasoning(message.get("content") or "")
        if not text:
            raise ProviderError(
                f"{self.settings.model} returned an empty answer. This usually means "
                "the reply was all reasoning and hit the token ceiling; try a larger "
                "max_tokens or a different model."
            )
        return text

    # ---------------------------------------------------------------- errors

    def _http_hint(self, exc: urllib.error.HTTPError) -> str:
        detail = ""
        try:
            body = exc.read().decode("utf-8", "replace")
            # An error page is markup, not a message. Pasting a wall of HTML
            # into someone's terminal buries the status code, which is the
            # part that actually tells them what to do.
            if "<html" in body[:200].lower():
                detail = ""
            else:
                detail = " ".join(body.split())[:300]
        except Exception:  # noqa: BLE001 - the status code is the useful part
            pass
        if exc.code == 404:
            if self._is_local:
                return (
                    f"{self.settings.base_url} has no model called {self.settings.model!r}. "
                    f"Install it first:  ollama pull {self.settings.model}"
                )
            # A hosted endpoint cannot be "pulled" to. Free tiers retire model
            # names regularly, so a 404 there usually means the name has moved.
            return (
                f"{self.settings.base_url} has no model called {self.settings.model!r}. "
                "Check the provider's current model list and update STOIC_MODEL — "
                "hosted free tiers retire model names often."
            )
        if exc.code in (401, 403):
            if self._is_local:
                return (
                    f"{self.settings.base_url} rejected the credentials. Set STOIC_API_KEY "
                    "if this endpoint needs one (a local Ollama does not)."
                )
            missing = "STOIC_API_KEY is not set" if not self.settings.api_key else "the key was rejected"
            return (
                f"{self.settings.base_url} rejected the credentials — {missing}. "
                "Check STOIC_API_KEY in your .env."
            )
        return f"{self.settings.base_url} returned HTTP {exc.code}. {detail}".strip()

    @property
    def _is_local(self) -> bool:
        """Whether the endpoint is a model server on this machine.

        Advice differs entirely: a local server can be started and pulled to, a
        hosted one can only be configured differently.
        """
        host = self.settings.base_url
        return "localhost" in host or "127.0.0.1" in host

    def _offline_hint(self, exc: urllib.error.URLError) -> str:
        host = self.settings.base_url
        if self._is_local:
            return (
                f"Nothing is listening at {host} ({exc.reason}). Start your model "
                "server first — for Ollama that is `ollama serve`, and check the model "
                f"is installed with `ollama pull {self.settings.model}`."
            )
        return f"Could not reach {host} ({exc.reason})."
