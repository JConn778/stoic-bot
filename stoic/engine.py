"""Orchestration: retrieve, generate, verify, and only then hand anything back.

Nothing reaches the user until it has passed `stoic.citations.validate`. That is
why answers are not streamed token-by-token: unverified text is exactly what
this project exists to avoid showing.
"""

from __future__ import annotations

import concurrent.futures
from dataclasses import dataclass, field
from typing import Callable, Iterable, Sequence

import anthropic

from stoic import citations, prompts, retrieval
from stoic.citations import ValidationResult
from stoic.config import Settings
from stoic.corpus import CorpusStore, Passage
from stoic.personas import all_personas
from stoic.retrieval import Retrieval

MAX_TOKENS = 8000
REPAIR_ATTEMPTS = 1
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass
class Turn:
    role: str
    content: str


@dataclass
class Answer:
    speaker: str
    speaker_id: str
    text: str
    citations: list[dict] = field(default_factory=list)
    grounded: bool = True
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "speaker": self.speaker,
            "speaker_id": self.speaker_id,
            "text": self.text,
            "citations": self.citations,
            "grounded": self.grounded,
            "notes": self.notes,
        }


@dataclass
class CouncilResult:
    voices: list[Answer]
    synthesis: Answer | None = None

    def as_dict(self) -> dict:
        return {
            "voices": [v.as_dict() for v in self.voices],
            "synthesis": self.synthesis.as_dict() if self.synthesis else None,
        }


def build_client(settings: Settings) -> anthropic.Anthropic:
    """Construct the API client from whichever credential the user actually has.

    An unset ANTHROPIC_API_KEY does not mean there are no credentials: the SDK
    also resolves ANTHROPIC_AUTH_TOKEN, an `ant auth login` profile, and
    workload identity federation. Passing api_key=None explicitly would skip
    that chain, so the bare constructor is used when no key is configured.
    """
    if settings.api_key:
        return anthropic.Anthropic(api_key=settings.api_key)
    return anthropic.Anthropic()


class StoicEngine:
    def __init__(
        self,
        store: CorpusStore,
        settings: Settings,
        client: anthropic.Anthropic | None = None,
    ):
        self.store = store
        self.settings = settings
        self.client = client or build_client(settings)

    # ----------------------------------------------------------- model calls

    def _complete(
        self,
        system: str,
        messages: list[dict],
        *,
        effort: str = "high",
    ) -> str:
        """One verified-later completion. Returns the assistant's text."""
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
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": effort},
        )
        try:
            response = self.client.beta.messages.create(
                **kwargs, betas=[FALLBACK_BETA], fallbacks="default"
            )
        except (anthropic.BadRequestError, anthropic.NotFoundError):
            # Account without the server-side fallback beta: same request, no
            # fallback routing.
            response = self.client.messages.create(**kwargs)

        if getattr(response, "stop_reason", None) == "refusal":
            raise RuntimeError(
                "The model declined this request. Rephrasing usually resolves it."
            )
        return "".join(
            block.text for block in response.content if getattr(block, "type", "") == "text"
        ).strip()

    # ------------------------------------------------------------ generation

    def _corpus_ids_for(self, markers: Iterable[str]) -> set[str]:
        """Which of these cited ids exist in the corpus at all.

        Lets the validator distinguish "you invented that reference" from
        "that reference is real but you were not given it this turn".
        """
        markers = list(markers)
        return {p.id for p in self.store.get_many(markers)} if markers else set()

    def _generate_verified(
        self,
        *,
        system: str,
        user_content: str,
        history: Sequence[Turn],
        allowed: dict[str, Passage],
        speaker: str,
        speaker_id: str,
        effort: str = "high",
    ) -> Answer:
        """Generate, verify against the corpus, and repair once if needed."""
        messages: list[dict] = [
            {"role": t.role, "content": t.content} for t in history
        ]
        messages.append({"role": "user", "content": user_content})

        last_result: ValidationResult | None = None
        for attempt in range(REPAIR_ATTEMPTS + 1):
            raw = self._complete(system, messages, effort=effort)
            result = citations.validate(
                raw,
                allowed,
                corpus_has=self._corpus_ids_for(citations.extract_markers(raw)),
            )
            last_result = result
            if result.ok:
                rendered = citations.render(raw, allowed)
                return Answer(
                    speaker=speaker,
                    speaker_id=speaker_id,
                    text=rendered.text,
                    citations=rendered.citations,
                    grounded=True,
                    notes=[v.detail for v in result.violations],
                )
            if attempt < REPAIR_ATTEMPTS:
                messages.append({"role": "assistant", "content": raw})
                messages.append({"role": "user", "content": result.repair_instructions()})

        return Answer(
            speaker=speaker,
            speaker_id=speaker_id,
            text=prompts.VERIFICATION_FAILED_MESSAGE,
            citations=[],
            grounded=False,
            notes=[v.detail for v in (last_result.violations if last_result else [])],
        )

    # ----------------------------------------------------------------- modes

    def counsel(self, question: str, history: Sequence[Turn] = ()) -> Answer:
        """A single grounded voice working the problem with the user."""
        found = retrieval.retrieve(
            self.store, question, limit=self.settings.passages_per_query
        )
        if not found.hits:
            return Answer(
                speaker="Stoic counsel",
                speaker_id="counsel",
                text=prompts.NO_MATERIAL_MESSAGE,
                grounded=True,
                notes=["No passage in the corpus matched this question."],
            )

        user_content = (
            f"{prompts.sources_block(retrieval.format_sources_block(found.hits), thin=found.is_thin(self.settings.relevance_floor))}"
            f"\n\n---\n\nThe person says:\n\n{question}"
        )
        return self._generate_verified(
            system=prompts.COUNSEL_SYSTEM,
            user_content=user_content,
            history=history,
            allowed=found.passages,
            speaker="Stoic counsel",
            speaker_id="counsel",
        )

    def council(
        self,
        question: str,
        history: Sequence[Turn] = (),
        *,
        on_voice: Callable[[Answer], None] | None = None,
        synthesize: bool = True,
    ) -> CouncilResult:
        """The room: each philosopher answers from their own works only."""
        # A philosopher speaks only if their own works gave them something to
        # say. That keeps the room honest: a voice appears because the corpus
        # supports it, not because it would round out the scene.
        per_persona: dict[str, Retrieval] = {}
        for persona in all_personas():
            found = retrieval.retrieve(
                self.store,
                question,
                work_ids=persona.work_ids,
                limit=self.settings.council_passages_per_voice,
            )
            if found.hits:
                per_persona[persona.id] = found

        if not per_persona:
            answer = Answer(
                speaker="Stoic counsel",
                speaker_id="counsel",
                text=prompts.NO_MATERIAL_MESSAGE,
                grounded=True,
            )
            if on_voice:
                on_voice(answer)
            return CouncilResult(voices=[answer])

        from stoic.personas import persona as get_persona

        def speak(persona_id: str) -> Answer:
            persona = get_persona(persona_id)
            found = per_persona[persona_id]
            user_content = (
                prompts.sources_block(
                    retrieval.format_sources_block(found.hits),
                    thin=found.is_thin(self.settings.relevance_floor),
                )
                + f"\n\n---\n\nThe person says:\n\n{question}"
            )
            return self._generate_verified(
                system=prompts.council_system(persona),
                user_content=user_content,
                history=history,
                allowed=found.passages,
                speaker=persona.name,
                speaker_id=persona.id,
                effort="medium",
            )

        # The voices are independent, so they are generated concurrently and
        # then re-ordered into the room's stable speaking order.
        order = list(per_persona)
        voices: list[Answer] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(order)) as pool:
            futures = {pool.submit(speak, pid): pid for pid in order}
            done: dict[str, Answer] = {}
            for future in concurrent.futures.as_completed(futures):
                answer = future.result()
                done[futures[future]] = answer
                if on_voice:
                    on_voice(answer)
            voices = [done[pid] for pid in order if pid in done]

        synthesis = None
        if synthesize and len(voices) > 1:
            synthesis = self._synthesize(question, voices, per_persona)
        return CouncilResult(voices=voices, synthesis=synthesis)

    def _synthesize(
        self,
        question: str,
        voices: Sequence[Answer],
        per_persona: dict[str, Retrieval],
    ) -> Answer | None:
        allowed: dict[str, Passage] = {}
        for found in per_persona.values():
            allowed.update(found.passages)

        transcript = "\n\n".join(
            f"{v.speaker} said:\n{v.text}" for v in voices if v.grounded
        )
        if not transcript:
            return None

        user_content = (
            prompts.sources_block(
                retrieval.format_sources_block(
                    [hit for found in per_persona.values() for hit in found.hits]
                ),
                thin=False,
            )
            + f"\n\n---\n\nThe person asked:\n\n{question}\n\n---\n\n"
            f"What was said in the room:\n\n{transcript}"
        )
        return self._generate_verified(
            system=prompts.SYNTHESIS_SYSTEM,
            user_content=user_content,
            history=(),
            allowed=allowed,
            speaker="The room",
            speaker_id="synthesis",
            effort="low",
        )
