"""The reported failure: Stoic-bot would not hold a conversation.

From real use. Someone answered the day's challenge with three paragraphs about
personas, archetypes and whose advice they are willing to take, then asked what
the philosophers made of it. What came back was:

    "I drafted an answer twice and it failed my own citation check both times."

and, in the room:

    "you haven't said anything about Stoicism yet. Let's focus on the philosophy."

Two causes, both reproduced here. The reply pipeline demanded a citation from
every answer over forty words, so a turn that engaged with the person rather
than with doctrine was withheld. And the challenge paths were given no
conversation history at all, so the model could assert someone had said nothing
immediately after they wrote three paragraphs.
"""

from stoic import citations
from stoic.engine import Turn
from tests.test_engine import make_engine
from tests.fixtures import build_fixture_store
from tests.test_citations import allowed_from


# The user's actual answer, condensed but in their words.
THEIR_ANSWER = (
    "I think doing anything to fit into a persona or archetype means you feel "
    "you need to be a certain way for others to approve of you. That said, if a "
    "Harvard philosophy professor approached me I would be more likely to "
    "listen than if an unkempt man on the street said the identical sentence. "
    "If the only reason you want someone to listen is to show off how much you "
    "know, I don't believe that's important."
)

# What a philosopher who is actually listening says back. It engages with what
# they said. It makes no claim about Stoic doctrine, so it cites nothing.
A_REAL_REPLY = (
    "This is not really about the cloak. It is about whose sentences you let "
    "through, and you have already noticed you sort people before they open "
    "their mouths.\n\n"
    "You said you would listen harder to the professor than to the man on the "
    "street saying the same words. That is the part worth sitting with."
)


def test_the_reply_that_was_refused_is_now_accepted():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    result = citations.validate(A_REAL_REPLY, allowed)
    assert result.ok, [v.detail for v in result.violations]
    assert result.cited_ids == []


def test_the_challenge_reply_reaches_the_model_with_the_conversation():
    """`history=()` was hardcoded on this path, so the model had no record of
    the exchange and could tell someone they had said nothing."""
    engine, client = make_engine([A_REAL_REPLY])
    answer, _ = engine.answer_challenge(
        "Look at what you put on today. Was any of it chosen to be read?",
        "So do you mean literally, or as a way of thinking about it?",
        form_id="inventory",
        theme="reputation",
        history=[
            Turn(role="assistant", content="Look at what you put on today."),
            Turn(role="user", content=THEIR_ANSWER),
        ],
    )
    assert answer.grounded

    sent = client.messages.calls[0]["messages"]
    delivered = " ".join(m["content"] for m in sent if isinstance(m.get("content"), str))
    assert "Harvard philosophy professor" in delivered, (
        "the model never saw what the person actually wrote"
    )


def test_a_substantive_answer_is_not_withheld_for_lacking_a_citation():
    """End to end: the exact shape of the reported failure."""
    engine, _ = make_engine([A_REAL_REPLY])
    answer, _ = engine.answer_challenge(
        "Was any of what you put on today chosen to be read by someone?",
        THEIR_ANSWER,
        form_id="inventory",
        theme="reputation",
    )
    assert answer.grounded, "a sincere answer must not earn a refusal"
    assert answer.withheld_reason is None


def test_doctrine_still_has_to_be_sourced_in_conversation():
    """The relaxation is bounded: talking freely is fine, asserting is not."""
    engine, _ = make_engine(
        [
            "The Stoics held that reputation is an indifferent and never worth "
            "a moment's concern, which settles what you are describing.",
        ] * 3
    )
    answer, _ = engine.answer_challenge(
        "Was any of what you put on today chosen to be read by someone?",
        THEIR_ANSWER,
        form_id="inventory",
        theme="reputation",
    )
    assert not answer.grounded
    assert answer.withheld_reason == "verification"
