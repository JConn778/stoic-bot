"""Model backends.

The engine does not care who answers, only that something returns text it can
verify. That separation is what lets this run on a free model on your own
machine: retrieval and citation checking happen locally either way, so the
model's job is narrow — reason over passages it was handed — and a smaller
model can do it honestly where it could not be trusted to recall the texts.
"""

from __future__ import annotations

from typing import Protocol, Sequence

from stoic.config import ANTHROPIC, LOCAL, Settings


class ProviderError(RuntimeError):
    """A backend could not be reached or refused the request."""


class Provider(Protocol):
    """Anything that can turn a system prompt and a transcript into text."""

    name: str

    def complete(
        self, system: str, messages: Sequence[dict], *, effort: str = "high"
    ) -> str: ...


def build_provider(settings: Settings) -> Provider:
    if settings.provider == ANTHROPIC:
        try:
            from stoic.providers.anthropic_backend import AnthropicProvider
        except ImportError as exc:  # the SDK is an optional extra
            raise ProviderError(
                "STOIC_PROVIDER=anthropic needs the Anthropic SDK, which is not "
                'installed. Either run  pip install -e ".[anthropic]"  or set '
                "STOIC_PROVIDER=local to use a free model on this machine."
            ) from exc

        return AnthropicProvider(settings)
    if settings.provider == LOCAL:
        from stoic.providers.openai_compatible import OpenAICompatibleProvider

        return OpenAICompatibleProvider(settings)
    raise ProviderError(f"unknown provider {settings.provider!r}")
