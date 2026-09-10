"""Orchestration: retrieve, generate, verify, and only then hand anything back.

Nothing reaches the user until it has passed `stoic.citations.validate`. That is
why answers are not streamed token-by-token: unverified text is exactly what
this project exists to avoid showing.
"""

from __future__ import annotations

import concurrent.futures
from dataclasses import dataclass, field
from typing import Callable, Iterable, Sequence

from stoic import challenges, citations, prompts, retrieval, streaming
from stoic.citations import ValidationResult
from stoic.config import Settings
from stoic.corpus import CorpusStore, Passage
from stoic.gloss import is_interpretive
from stoic.journal import Journal
from stoic.personas import all_personas
from stoic.providers import Provider, ProviderError, build_provider
from stoic.retrieval import Retrieval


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
    # The conversation is finished — either the work is done, or the texts have
    # nothing further and repeating that in softer words would be padding.
    closed: bool = False
    # Why an answer was withheld, when it was. "verification" means the draft
    # failed citation checking; "backend" means the model could not be reached.
    # Without this the interface reported a model outage as a failed citation
    # check, sending the reader to debug the wrong thing entirely.
    withheld_reason: str | None = None
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "speaker": self.speaker,
            "speaker_id": self.speaker_id,
            "text": self.text,
            "citations": self.citations,
            "grounded": self.grounded,
            "closed": self.closed,
            "withheld_reason": self.withheld_reason,
            "notes": self.notes,
        }


@dataclass
class CouncilResult:
    voices: list[Answer]
    synthesis: Answer | None = None

    @property
    def closed(self) -> bool:
        """Only the moderator can close the room."""
        return bool(self.synthesis and self.synthesis.closed)

    def as_dict(self) -> dict:
        return {
            "voices": [v.as_dict() for v in self.voices],
            "synthesis": self.synthesis.as_dict() if self.synthesis else None,
            "closed": self.closed,
        }


class StoicEngine:
    def __init__(
        self,
        store: CorpusStore,
        settings: Settings,
        provider: Provider | None = None,
        client=None,
        journal: Journal | None = None,
    ):
        self.store = store
        self.settings = settings
        # None when journalling is off, or when the file cannot be written.
        # Either way the rest of the engine behaves identically: a journal is
        # worth having and not worth refusing to answer over.
        if journal is not None:
            self.journal = journal
        elif settings.journal_path is not None:
            self.journal = Journal.open(settings.journal_path)
        else:
            self.journal = None
        if provider is not None:
            self.provider = provider
        elif client is not None:
            # A raw Anthropic client, as tests and older callers supply.
            from stoic.providers.anthropic_backend import AnthropicProvider

            self.provider = AnthropicProvider(settings, client=client)
        else:
            self.provider = build_provider(settings)

    def _record(self, **fields) -> None:
        """Note a turn, if there is a journal. Never raises."""
        if self.journal is None:
            return
        self.journal.record(**fields)

    # ----------------------------------------------------------- model calls

    def _complete(self, system: str, messages: list[dict], *, effort: str = "high") -> str:
        return self.provider.complete(system, messages, effort=effort)

    def _can_stream(self) -> bool:
        return callable(getattr(self.provider, "stream", None))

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
        may_close: bool = False,
        require_citations: bool = True,
        also_quotable: Sequence[str] = (),
        withheld_message: str | None = None,
    ) -> Answer:
        """Generate, verify against the corpus, and repair once if needed.

        `require_citations=False` relaxes only the demand that the answer cite
        something. Every other check still runs: a passage id that was not
        supplied, and a quotation that is not verbatim in the passage it is
        attributed to, are still hard failures. It is for turns that are not
        claims about Stoic thought at all — explaining what a question meant —
        where insisting on a citation would force the model to attach one to a
        sentence that is not making a philosophical claim.
        """
        messages: list[dict] = [
            {"role": t.role, "content": t.content} for t in history
        ]
        messages.append({"role": "user", "content": user_content})

        last_result: ValidationResult | None = None
        raw = ""
        attempts = max(0, self.settings.repair_attempts)
        for attempt in range(attempts + 1):
            try:
                raw = self._complete(system, messages, effort=effort)
            except ProviderError as exc:
                return Answer(
                    speaker=speaker,
                    speaker_id=speaker_id,
                    text=str(exc),
                    grounded=False,
                    withheld_reason="backend",
                    notes=["The model backend could not be reached."],
                )
            # A closing sentinel is stripped either way; only counsel and the
            # moderator may actually end things, so one philosopher cannot walk
            # out of the room on everyone else's behalf.
            closed = may_close and prompts.CLOSE_SENTINEL in raw
            raw = raw.replace(prompts.CLOSE_SENTINEL, "").strip()

            # Normalise once, so validation and rendering see identical text.
            raw = citations.normalize_markers(raw, allowed)
            result = citations.validate(
                raw,
                allowed,
                corpus_has=self._corpus_ids_for(citations.extract_markers(raw)),
                require_citations=require_citations,
                also_quotable=also_quotable,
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
                    closed=closed,
                    notes=[v.detail for v in result.violations],
                )
            if attempt < attempts:
                messages.append({"role": "assistant", "content": raw})
                messages.append({"role": "user", "content": result.repair_instructions()})

        return Answer(
            speaker=speaker,
            speaker_id=speaker_id,
            text=withheld_message or prompts.VERIFICATION_FAILED_MESSAGE,
            citations=[],
            grounded=False,
            withheld_reason="verification",
            notes=[v.detail for v in (last_result.violations if last_result else [])],
        )

    def _generate_streaming(
        self,
        *,
        system: str,
        user_content: str,
        history: Sequence[Turn],
        allowed: dict[str, Passage],
        speaker: str,
        speaker_id: str,
        on_paragraph,
        effort: str = "high",
        may_close: bool = False,
        require_citations: bool = True,
        also_quotable: Sequence[str] = (),
    ) -> Answer | None:
        """Verify and hand over each paragraph as the model finishes writing it.

        The guarantee is untouched. Every check `validate` makes is decided by
        the passages retrieved before generation began, so a paragraph checked
        alone gets the same verdict it would get inside the whole answer - and
        nothing unverified is ever handed over. What changes is only *when* the
        verified parts arrive: on a local model that is ten seconds of silence
        turned into an answer that begins immediately.

        Returns None when the caller should fall back to `_generate_verified`,
        which happens whenever nothing has been handed over yet. That keeps the
        repair round - regenerate and try again - for the case it was written
        for, and avoids the one thing streaming cannot do, which is unsay
        something already spoken.
        """
        messages = [{"role": t.role, "content": t.content} for t in history]
        messages.append({"role": "user", "content": user_content})

        stream = streaming.ParagraphStream()
        order: list[str] = []          # citation numbering, continued across calls
        kept: list[str] = []           # the rendered paragraphs handed over
        citations_so_far: list[dict] = []
        closed = False
        failure = None

        def take(paragraph: str) -> bool:
            """Check one finished paragraph. False means stop the answer here."""
            nonlocal closed, failure
            if may_close and prompts.CLOSE_SENTINEL in paragraph:
                closed = True
            paragraph = paragraph.replace(prompts.CLOSE_SENTINEL, "").strip()
            if not paragraph:
                return True
            paragraph = citations.normalize_markers(paragraph, allowed)
            result = citations.validate(
                paragraph,
                allowed,
                corpus_has=self._corpus_ids_for(citations.extract_markers(paragraph)),
                require_citations=require_citations,
                also_quotable=also_quotable,
            )
            if not result.ok:
                failure = result
                return False
            rendered = citations.render(paragraph, allowed, order)
            kept.append(rendered.text)
            citations_so_far[:] = rendered.citations
            on_paragraph(rendered.text, rendered.citations)
            return True

        try:
            for delta in self.provider.stream(system, messages, effort=effort):
                for paragraph in stream.feed(delta):
                    if not take(paragraph):
                        break
                if failure is not None:
                    break
            else:
                for paragraph in stream.finish():
                    if not take(paragraph):
                        break
        except ProviderError:
            # Nothing has been shown yet if this fired before the first
            # paragraph; if it fired after, the caller still gets what was
            # verified. Either way `complete` will report the outage properly.
            if not kept:
                return None

        if not kept:
            return None

        if failure is not None:
            # Paragraphs already handed over were each verified and stand. The
            # rest cannot be sourced, and saying so is the honest end - a
            # retraction is not available once something has been spoken.
            note = prompts.STREAM_CUT_SHORT
            kept.append(note)
            on_paragraph(note, citations_so_far)

        return Answer(
            speaker=speaker,
            speaker_id=speaker_id,
            text="\n\n".join(kept),
            citations=citations_so_far,
            grounded=True,
            closed=closed,
            notes=[v.detail for v in (failure.violations if failure else [])],
        )

    # ----------------------------------------------------------------- gloss

    def gloss(self, passage_id: str) -> str | None:
        """A plain-English restatement of one passage - a reading aid, not a
        new claim needing its own citation.

        The passage beside it is already the verified thing; this only has to
        reword it, not source it further, which is why it does not go through
        `_generate_verified`. What it is guarded against is drift the other
        way - restating turning into interpreting - via `gloss.is_interpretive`.
        See that module for why faithfulness itself is not mechanically
        checked here the way a quotation is.

        None on any failure: no such passage, the backend is unreachable, or
        every attempt drifted into interpretation. A reading aid that cannot
        be produced is simply not offered, the same posture the journal and
        the microphone take toward their own failure modes.
        """
        found = self.store.get_many([passage_id])
        if not found:
            return None
        passage = found[0]

        messages = [
            {"role": "user", "content": f"PASSAGE ({passage.reference}):\n\n{passage.text}"}
        ]
        attempts = max(0, self.settings.repair_attempts)
        for attempt in range(attempts + 1):
            try:
                raw = self._complete(prompts.GLOSS_SYSTEM, messages, effort="low")
            except ProviderError:
                return None
            text = raw.strip()
            if text and not is_interpretive(text):
                return text
            if attempt < attempts:
                messages.append({"role": "assistant", "content": raw})
                messages.append({"role": "user", "content": prompts.GLOSS_REPAIR})
        return None

    # ------------------------------------------------------------ challenges

    def daily_challenge(self, day=None) -> Answer:
        """The day's challenge: the Stoics putting a question, unprompted.

        Grounded like everything else — the challenge exists because a passage
        supports it, and it cites that passage. The *form* of the question comes
        from `stoic.challenges` and is product design, not a Stoic claim.
        """
        # What has already been worked through lately, so the cycle does not
        # come back round to a challenge that was answered a fortnight ago.
        recent = self.journal.recent_pairings() if self.journal else None
        form, theme, query = challenges.for_date(day, recent=recent)
        found = retrieval.retrieve(
            self.store, query, limit=self.settings.passages_per_query
        )
        if not found.hits:
            return Answer(
                speaker="Today's challenge",
                speaker_id="challenge",
                text=prompts.NO_MATERIAL_MESSAGE,
                grounded=True,
                notes=[f"No passage matched the theme {theme!r}."],
            )

        user_content = (
            prompts.sources_block(
                retrieval.format_sources_block(found.hits),
                thin=found.is_thin(self.settings.relevance_floor),
            )
            + "\n\n---\n\n"
            + prompts.challenge_prompt(form.shape, form.instruction, theme)
        )
        answer = self._generate_verified(
            system=prompts.CHALLENGE_SYSTEM,
            user_content=user_content,
            history=(),
            allowed=found.passages,
            speaker="Today's challenge",
            speaker_id="challenge",
            withheld_message=prompts.CHALLENGE_VERIFICATION_FAILED,
        )
        answer.notes.append(f"form={form.id} theme={theme}")
        return answer

    def answer_challenge(
        self,
        challenge: str,
        reply: str,
        *,
        form_id: str,
        theme: str | None = None,
        press_count: int = 0,
        history: Sequence[Turn] = (),
    ) -> tuple[Answer, bool]:
        """Judge a reply to a challenge. Returns (answer, pressed).

        `pressed` tells the caller whether this was a push for a better answer,
        so the count can rise and the cap in `stoic.challenges` can be honoured.
        """
        form = next((f for f in challenges.FORMS if f.id == form_id), challenges.FORMS[0])

        # A question ABOUT the challenge is neither an answer nor a refusal to
        # give one, and judging it as either is wrong. Someone who does not yet
        # know what is being asked cannot answer it, and the previous behaviour
        # ran their question through a pipeline that requires every claim to be
        # traceable to a passage — so "what do you mean?" was withheld as
        # ungrounded, which it is, because it is not a claim at all.
        #
        # Answering it does not weaken the guarantee. Verification still runs:
        # a fabricated passage id or an invented quotation is still rejected.
        # Only the requirement to cite is lifted, because explaining your own
        # wording is not a claim about Stoic thought and should not pretend to
        # be one. The prompt forbids introducing doctrine here.
        if challenges.is_clarifying_question(reply):
            theme_query = challenges.query_for_theme(theme or "") if theme else None
            if theme_query is None:
                _, _, theme_query = challenges.for_date()
            found = retrieval.retrieve(
                self.store, theme_query, limit=self.settings.passages_per_query
            )
            answer = self._generate_verified(
                system=prompts.CHALLENGE_CLARIFY_SYSTEM,
                user_content=(
                    prompts.sources_block(
                        retrieval.format_sources_block(found.hits), thin=False
                    )
                    + "\n\n---\n\n"
                    + prompts.challenge_clarify_prompt(challenge, reply)
                ),
                history=history,
                allowed=found.passages,
                speaker="Today's challenge",
                speaker_id="challenge",
                require_citations=False,
                withheld_message=prompts.CHALLENGE_VERIFICATION_FAILED,
            )
            # Not a press: the challenge is still unanswered and still open.
            return answer, False

        # An outright non-answer is answered without spending a model call.
        # This is deliberately narrow: a short reply can be an excellent one.
        if press_count < challenges.MAX_PRESSES and challenges.is_non_answer(reply):
            return (
                Answer(
                    speaker="Today's challenge",
                    speaker_id="challenge",
                    text=prompts.NON_ANSWER_PRESS,
                    grounded=True,
                    notes=["Pressed without a model call: the reply was a non-answer."],
                ),
                True,
            )

        # Judge the reply against the ground the challenge was built on. The
        # raw text of a challenge and its answer shares little vocabulary with
        # a 17th-century translation, so retrieving on that alone returns
        # nothing and leaves the model with no passages it is allowed to cite -
        # hence folding the person's own words into the query below. But that
        # can shift retrieval onto a different top passage than the theme
        # alone would (confirmed: it does, for most themes, once a real reply
        # is mixed in), and if the model then refers back to what the
        # challenge itself just showed it, a passage that was genuinely given
        # one turn ago gets rejected as not given this turn. So both
        # retrievals are kept and merged, not just the diluted one - see
        # retrieval.merge.
        theme_query = challenges.query_for_theme(theme or "") if theme else None
        if theme_query is None:
            _, day_theme, theme_query = challenges.for_date()
        on_theme = retrieval.retrieve(
            self.store, theme_query, limit=self.settings.passages_per_query
        )
        on_reply = retrieval.retrieve(
            self.store,
            f"{theme_query} {reply}",
            limit=self.settings.passages_per_query,
        )
        found = retrieval.merge(
            on_theme, on_reply, limit=2 * self.settings.passages_per_query
        )
        user_content = (
            prompts.sources_block(
                retrieval.format_sources_block(found.hits),
                thin=found.is_thin(self.settings.relevance_floor),
            )
            + "\n\n---\n\n"
            + prompts.challenge_reply_prompt(
                challenge, reply, press_count, challenges.MAX_PRESSES, form.good_answer
            )
        )
        answer = self._generate_verified(
            system=prompts.CHALLENGE_REPLY_SYSTEM,
            user_content=user_content,
            # Without the exchange so far the model has no record of what was
            # said, and can tell someone they have said nothing about Stoicism
            # when they have just written three paragraphs about it.
            history=history,
            allowed=found.passages,
            speaker="Today's challenge",
            speaker_id="challenge",
            withheld_message=prompts.CHALLENGE_REPLY_VERIFICATION_FAILED,
        )
        # The cap is enforced here, not left to the model's discretion.
        pressed = press_count < challenges.MAX_PRESSES and answer.text.rstrip().endswith("?")
        self._record(
            kind="challenge",
            asked=challenge,
            said=reply,
            reply=answer.text,
            speaker=answer.speaker,
            form_id=form_id,
            theme=theme,
            citations=answer.citations,
            grounded=answer.grounded,
        )
        return answer, pressed

    # ----------------------------------------------------------------- modes

    def counsel(
        self,
        question: str,
        history: Sequence[Turn] = (),
        on_paragraph=None,
    ) -> Answer:
        """A single grounded voice working the problem with the user.

        Given `on_paragraph`, each paragraph is handed over the moment it has
        passed citation checking rather than at the end - which is the whole
        difference between an answer that begins now and one that begins in
        fifteen seconds. It falls back to generating the answer whole whenever
        the provider cannot stream, or when the first paragraph fails and a
        repair round is still worth trying.
        """
        found = retrieval.retrieve(
            self.store, question, limit=self.settings.passages_per_query
        )
        if not found.hits:
            # Saying "I can't ground that" a second time, in softer words, would
            # be padding. If this wall has already been hit in this
            # conversation, say so once more and leave.
            already_said = any(
                turn.role == "assistant" and prompts.NO_MATERIAL_FRAGMENT in turn.content
                for turn in history
            )
            return Answer(
                speaker="Stoic counsel",
                speaker_id="counsel",
                text=(
                    prompts.NO_MATERIAL_CLOSING
                    if already_said
                    else prompts.NO_MATERIAL_MESSAGE
                ),
                grounded=True,
                closed=already_said,
                notes=["No passage in the corpus matched this question."],
            )

        # What they have said before about this, if anything. Their words are
        # quotable but never citable - see `citations.validate`.
        earlier = self.journal.related(question) if self.journal else []
        earlier_block = prompts.earlier_block(earlier)
        quotable = [f"{e.asked} {e.said}" for e in earlier]

        user_content = (
            f"{prompts.sources_block(retrieval.format_sources_block(found.hits), thin=found.is_thin(self.settings.relevance_floor))}"
            + (f"\n\n---\n\n{earlier_block}" if earlier_block else "")
            + f"\n\n---\n\nThe person says:\n\n{question}"
        )
        answer = None
        if on_paragraph is not None and self._can_stream():
            answer = self._generate_streaming(
                system=prompts.COUNSEL_SYSTEM,
                user_content=user_content,
                history=history,
                allowed=found.passages,
                speaker="Stoic counsel",
                speaker_id="counsel",
                on_paragraph=on_paragraph,
                may_close=True,
                also_quotable=quotable,
            )
        if answer is None:
            answer = self._generate_verified(
                system=prompts.COUNSEL_SYSTEM,
                user_content=user_content,
                history=history,
                allowed=found.passages,
                speaker="Stoic counsel",
                speaker_id="counsel",
                may_close=True,
                also_quotable=quotable,
            )
        self._record(
            kind="counsel",
            # Named now so this turn is findable later. Without it only
            # challenges would ever be recalled, since only they carry a theme,
            # and most of what anyone brings arrives as a question.
            theme=challenges.theme_for(question),
            asked=question,
            reply=answer.text,
            speaker=answer.speaker,
            citations=answer.citations,
            grounded=answer.grounded,
        )
        return answer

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
        workers = max(1, min(len(order), self.settings.max_parallel_voices))
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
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
            may_close=True,
        )
