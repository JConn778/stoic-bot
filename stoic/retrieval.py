"""Select the passages a turn is allowed to be built from.

Retrieval decides what the model may read; `stoic.citations` decides what it
may claim. Keeping those separate is deliberate - the model can only ever cite
what this module handed it, so a weak retrieval degrades into "the texts I can
check do not address this", never into invention.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from stoic import lexicon
from stoic.corpus import CorpusStore, Passage
from stoic.corpus.store import SearchHit
from stoic.textutil import content_words

# Keep one long letter or chapter from crowding out every other voice.
MAX_PER_LOCUS = 2
MAX_PER_WORK = 6


@dataclass
class Retrieval:
    hits: list[SearchHit] = field(default_factory=list)
    terms: list[str] = field(default_factory=list)
    concept_matched: bool = False
    top_score: float = 0.0

    @property
    def passages(self) -> dict[str, Passage]:
        return {hit.passage.id: hit.passage for hit in self.hits}

    @property
    def ids(self) -> list[str]:
        return [hit.passage.id for hit in self.hits]

    def is_thin(self, floor: float) -> bool:
        """True when nothing convincing came back.

        This is a hint to the prompt, not a gate: the citation validator is what
        actually prevents an ungrounded answer. It exists so the model is told
        when it is working from scraps.
        """
        if not self.hits:
            return True
        return not self.concept_matched and self.top_score < floor


def diversify(
    hits: Sequence[SearchHit],
    limit: int,
    *,
    max_per_locus: int = MAX_PER_LOCUS,
    max_per_work: int = MAX_PER_WORK,
) -> list[SearchHit]:
    """Trim to `limit` hits without letting one work dominate the context."""
    per_locus: dict[tuple[str, str], int] = {}
    per_work: dict[str, int] = {}
    kept: list[SearchHit] = []
    overflow: list[SearchHit] = []

    for hit in hits:
        passage = hit.passage
        locus_key = (passage.work_id, passage.locus)
        if (
            per_locus.get(locus_key, 0) >= max_per_locus
            or per_work.get(passage.work_id, 0) >= max_per_work
        ):
            overflow.append(hit)
            continue
        per_locus[locus_key] = per_locus.get(locus_key, 0) + 1
        per_work[passage.work_id] = per_work.get(passage.work_id, 0) + 1
        kept.append(hit)
        if len(kept) >= limit:
            return kept

    # Backfill from what the caps excluded rather than return a short list.
    for hit in overflow:
        if len(kept) >= limit:
            break
        kept.append(hit)
    return kept


def retrieve(
    store: CorpusStore,
    query: str,
    *,
    work_ids: Sequence[str] | None = None,
    limit: int = 14,
) -> Retrieval:
    """Find the passages most relevant to `query`, optionally within some works."""
    own_words = content_words(query)
    expanded = lexicon.expand(query)
    concept_matched = len(expanded) > len(own_words)

    # Two passes: the user's own wording first, then the widened vocabulary.
    # Merging keeps a literal match ahead of a merely thematic one.
    merged: dict[str, SearchHit] = {}
    for terms, weight in ((own_words, 1.0), (expanded, 0.85)):
        if not terms:
            continue
        for hit in store.search(terms, work_ids=work_ids, limit=limit * 4):
            scored = SearchHit(passage=hit.passage, score=hit.score * weight)
            existing = merged.get(hit.passage.id)
            if existing is None or scored.score > existing.score:
                merged[hit.passage.id] = scored

    ranked = sorted(merged.values(), key=lambda h: h.score, reverse=True)
    kept = diversify(ranked, limit)
    return Retrieval(
        hits=kept,
        terms=expanded,
        concept_matched=concept_matched,
        top_score=ranked[0].score if ranked else 0.0,
    )


def merge(*retrievals: Retrieval, limit: int) -> Retrieval:
    """Combine several retrievals into the passages any of them found.

    For judging a challenge reply against "the ground the challenge was built
    on": that ground is the theme's own retrieval, computed with the same
    query `daily_challenge` used, completely unrelated to whatever the
    person's answer happens to share vocabulary with. Mixing their words into
    a single query to retrieve the reply's passages can - and in testing,
    routinely does - return a different top passage than the theme alone
    would, because a long personal answer widens the lexicon match. If the
    model then does what the challenge itself invited it to do and refers back
    to a passage it was just shown, and that passage did not survive into this
    turn's differently-retrieved set, `citations.validate` rejects it as
    "uncontexted" - real, but not given this turn - which is backwards: it was
    given, one turn ago, for the exact purpose of being built on.

    So the reply is retrieved twice - once on the theme alone, once with the
    person's words folded in - and both are merged here rather than choosing
    between them. `limit` should leave room for both in the ordinary case
    (each retrieval already capped at its own limit) rather than being set
    tight enough to force a choice.
    """
    merged: dict[str, SearchHit] = {}
    for found in retrievals:
        for hit in found.hits:
            existing = merged.get(hit.passage.id)
            if existing is None or hit.score > existing.score:
                merged[hit.passage.id] = hit
    ranked = sorted(merged.values(), key=lambda h: h.score, reverse=True)
    return Retrieval(
        hits=diversify(ranked, limit),
        terms=sorted({term for found in retrievals for term in found.terms}),
        concept_matched=any(found.concept_matched for found in retrievals),
        top_score=max((found.top_score for found in retrievals), default=0.0),
    )


def format_sources_block(hits: Sequence[SearchHit]) -> str:
    """Render retrieved passages for the model's context.

    Each entry leads with the id the model must cite, so the mapping from
    marker to text is unambiguous.
    """
    lines: list[str] = []
    for hit in hits:
        p = hit.passage
        lines.append(
            f"[[{p.id}]] {p.reference} — {p.author_name} "
            f"(tr. {p.translator}, {p.translation_year})\n{p.text}"
        )
    return "\n\n".join(lines)
