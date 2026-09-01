"""The Anthropic backend."""

from __future__ import annotations

from typing import Sequence

import anthropic

from stoic.config import Settings
from stoic.providers import ProviderError

MAX_TOKENS = 8000
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, settings: Settings, client: anthropic.Anthropic | None = None):
        self.settings = settings
        self.client = client or self._build_client(settings)

    @staticmethod
    def _build_client(settings: Settings) -> anthropic.Anthropic:
        """Use the SDK's full credential chain, not just an env var.

        An unset ANTHROPIC_API_KEY does not mean there are no credentials: the
        SDK also resolves ANTHROPIC_AUTH_TOKEN, an `ant auth login` profile,
        and workload identity federation. Passing api_key=None explicitly would
        skip that chain, so the bare constructor is used when no key is set.
        """
        if settings.api_key:
            return anthropic.Anthropic(api_key=settings.api_key)
        return anthropic.Anthropic()

    def complete(
        self, system: str, messages: Sequence[dict], *, effort: str = "high"
    ) -> str:
        system_blocks = [
            {
                "type": "text",
                "text": system,
                # The system prompt is identical across turns of a mode, so it
                # is the natural cache breakpoint.
                "cache_control": {"type": "ephemeral"},
            }
        ]
        kwargs = dict(
            model=self.settings.model,
            max_tokens=MAX_TOKENS,
            system=system_blocks,
            messages=list(messages),
            thinking={"type": "adaptive"},
            output_config={"effort": effort},
        )
        try:
            response = self.client.beta.messages.create(
                **kwargs, betas=[FALLBACK_BETA], fallbacks="default"
            )
        except (anthropic.BadRequestError, anthropic.NotFoundError):
            # Account without the server-side fallback beta: same request,
            # no fallback routing.
            response = self.client.messages.create(**kwargs)

        if getattr(response, "stop_reason", None) == "refusal":
            raise ProviderError(
                "The model declined this request. Rephrasing usually resolves it."
            )
        return "".join(
            block.text
            for block in response.content
            if getattr(block, "type", "") == "text"
        ).strip()
