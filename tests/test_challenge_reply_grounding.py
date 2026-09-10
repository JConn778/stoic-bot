"""Reported from real use: someone answered the day's challenge with a long,
specific, honest answer - exactly the kind of reply the challenge exists to
get - and both drafts of the reply failed citation checking, leaving them with
"I drafted an answer twice and it failed my own citation check both times...
Try narrowing the question." That advice does not fit: they did not ask a
question, they answered one, and the wording reads as though their answer was
the thing rejected, when it was this reply that could not be written grounded.

Two things were wrong, and this covers both.
"""

from __future__ import annotations

from stoic import prompts
from stoic.corpus.models import Passage
from stoic.corpus.store import SearchHit
from stoic.engine import StoicEngine
from stoic.retrieval import Retrieval, merge
from tests.fixtures import build_fixture_store
from tests.test_engine import FakeClient, make_engine, make_settings


# ----------------------------------------------------- the withheld message


CHALLENGE = "Someone took credit for your work. What would you spend the next hour doing?"
LONG_HONEST_REPLY = (
    "I wouldn't say anything for an hour. It's too reactive right now. Nothing "
    "I say in the moment reflects well on me, and I'd rather be known for the "
    "work than for how I handled being upset about it."
)


def test_a_failed_reply_says_the_reply_failed_not_the_answer():
    """The exact case reported: two fabricated drafts in a row must produce
    the challenge-specific message, not the generic one written for an
    open-ended question."""
    engine, _ = make_engine([
        "As the Stoics held [[meditations:99.99]], say nothing for now.",
        "As the Stoics held [[meditations:99.99]], say nothing for now.",
    ])
    answer, _ = engine.answer_challenge(
        CHALLENGE, LONG_HONEST_REPLY, form_id="hypothetical", theme="control"
    )
    assert not answer.grounded
    assert answer.text == prompts.CHALLENGE_REPLY_VERIFICATION_FAILED
    assert "narrow the question" not in answer.text.lower()
    assert "your answer" in answer.text and "stands as you gave it" in answer.text


def test_posing_the_challenge_itself_gets_its_own_message_too():
    """Not just the reply: if the app's own attempt to pose the day's
    challenge fails checking, "narrow the question" is nonsensical there too -
    there is no user question at all yet."""
    store = build_fixture_store()
    fabrication = "As the Stoics held [[meditations:99.99]], so it goes."
    client = FakeClient([fabrication, fabrication])
    engine = StoicEngine(store, make_settings(), client=client)
    answer = engine.daily_challenge()
    assert not answer.grounded
    assert answer.text == prompts.CHALLENGE_VERIFICATION_FAILED


def test_a_grounded_reply_is_unaffected_by_either_message():
    """The common case: nothing about this change touches a reply that
    passes checking on the first try."""
    engine, _ = make_engine(["A fair answer, and there is nothing more to add."])
    answer, _ = engine.answer_challenge(
        CHALLENGE, LONG_HONEST_REPLY, form_id="hypothetical", theme="control"
    )
    assert answer.grounded
    assert answer.text != prompts.CHALLENGE_REPLY_VERIFICATION_FAILED


def test_counsel_keeps_the_generic_message():
    """Only the challenge paths change. A counsel question that fails twice
    still gets the message written for it - "narrow the question" is correct
    advice there."""
    engine, _ = make_engine([
        "The Stoics held this [[meditations:99.99]].",
        "The Stoics held this [[meditations:99.99]].",
    ])
    answer = engine.counsel("what should I do about my job")
    assert not answer.grounded
    assert answer.text == prompts.VERIFICATION_FAILED_MESSAGE


# --------------------------------------------------------- the retrieval fix


def _passage(id_, work_id, locus, text):
    return Passage(id=id_, work_id=work_id, author_id="epictetus", locus=locus,
                   part=0, text=text, source_url="https://example.invalid")


def test_merge_keeps_a_passage_that_only_one_retrieval_found():
    """The mechanism behind the fix: two retrievals for the same turn can
    disagree about what is most relevant, and neither should silently lose to
    the other."""
    only_in_theme = _passage("meditations:4.7", "meditations", "4.7", "on judgement")
    only_in_reply = _passage("discourses:1.25", "discourses", "1.25", "on disturbance")

    on_theme = Retrieval(hits=[SearchHit(passage=only_in_theme, score=10.0)],
                          terms=["judgement"], concept_matched=True, top_score=10.0)
    on_reply = Retrieval(hits=[SearchHit(passage=only_in_reply, score=20.0)],
                          terms=["disturbance"], concept_matched=True, top_score=20.0)

    combined = merge(on_theme, on_reply, limit=8)
    assert set(combined.ids) == {"meditations:4.7", "discourses:1.25"}
    # The higher-scoring retrieval's top score is reported, not lost either.
    assert combined.top_score == 20.0


def test_merge_prefers_the_higher_score_for_a_passage_in_both():
    passage = _passage("meditations:4.7", "meditations", "4.7", "on judgement")
    weak = Retrieval(hits=[SearchHit(passage=passage, score=5.0)], terms=[], top_score=5.0)
    strong = Retrieval(hits=[SearchHit(passage=passage, score=15.0)], terms=[], top_score=15.0)
    combined = merge(weak, strong, limit=8)
    assert combined.hits[0].score == 15.0


def test_the_challenge_s_own_ground_survives_into_the_reply_even_when_the_answer_dilutes_retrieval():
    """The engine-level version of the fix. A reply that would - on its own -
    retrieve something other than the theme's own passages must still be able
    to cite what the challenge itself was grounded in, because that passage
    really was given, one turn ago.
    """
    import stoic.engine as engine_module

    grounding = _passage("meditations:4.7", "meditations", "4.7", "on judgement")
    unrelated = _passage("discourses:2.5", "discourses", "2.5", "on wealth")

    theme_query = "opinion judgment assent appearance"  # challenges.query_for_theme("judgement")

    def fake_retrieve(store, query, *, work_ids=None, limit=14):
        if query.strip() == theme_query:
            # The pure theme query - exactly what daily_challenge used to
            # ground the challenge in the first place.
            return Retrieval(hits=[SearchHit(passage=grounding, score=10.0)],
                              terms=["judgement"], concept_matched=True, top_score=10.0)
        # Any query with the person's reply folded in retrieves something
        # else entirely - the dilution this whole fix is about.
        return Retrieval(hits=[SearchHit(passage=unrelated, score=25.0)],
                          terms=["wealth"], concept_matched=True, top_score=25.0)

    engine, client = make_engine([
        # Cites the passage the CHALLENGE was grounded in, not whatever the
        # diluted reply-only retrieval would have surfaced.
        "You have already named the only thing that was ever yours to decide "
        "[[meditations:4.7]]."
    ])
    monkeypatch_target = engine_module.retrieval.retrieve
    engine_module.retrieval.retrieve = fake_retrieve
    try:
        answer, _ = engine.answer_challenge(
            CHALLENGE, LONG_HONEST_REPLY, form_id="hypothetical", theme="judgement"
        )
    finally:
        engine_module.retrieval.retrieve = monkeypatch_target

    assert answer.grounded, (
        "a passage the challenge was genuinely grounded in was rejected as "
        "not given this turn"
    )
    assert answer.citations and answer.citations[0]["reference"] == "Meditations 4.7"
