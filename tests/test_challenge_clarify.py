"""Asking what a challenge means must not be judged as answering it badly.

Reported from real use: the day's challenge opened by asserting something about
the person's life ("You're currently wearing a certain style of clothing"), they
asked whether it meant a hypothetical or their actual day, and the system fed
that question into the reply pipeline — which requires every claim to trace to a
passage. "What do you mean?" is not a claim, so it failed verification and the
answer was withheld. Being careful about the question got them a refusal.
"""

import pytest

from stoic import challenges, prompts
from tests.test_engine import make_engine


# --------------------------------------------------------------- detection

@pytest.mark.parametrize(
    "text",
    [
        "When you say that I'm wearing a certain style do you mean for me to "
        "imagine a scenario, or what I'm actually wearing right now?",
        "What do you mean by that?",
        "Are you asking about today specifically?",
        "Can you clarify what you're asking?",
        "Is this a hypothetical?",
        "I'm not sure what the question is asking. For context, are you after "
        "a real example?",
    ],
)
def test_questions_about_the_challenge_are_recognised(text):
    assert challenges.is_clarifying_question(text)


@pytest.mark.parametrize(
    "text",
    [
        # Genuine answers that happen to be questions. Treating these as
        # confusion would drop a real answer on the floor.
        "What would I even do differently? I checked my phone before I got out of bed.",
        "Three hours on my phone. Does that count?",
        "Why do I keep doing this?",
        # Answers containing the trigger words but not asking anything.
        "When you said attention goes where it is pulled, I thought of my inbox.",
        "I don't know.",
        "I spent the morning avoiding a conversation with my brother.",
    ],
)
def test_real_answers_are_not_mistaken_for_confusion(text):
    assert not challenges.is_clarifying_question(text)


def test_a_clarifying_question_is_not_also_a_non_answer():
    """The two detectors must not both claim the same reply."""
    q = "When you say that, do you mean today or in general?"
    assert challenges.is_clarifying_question(q)
    assert not challenges.is_non_answer(q)


# ------------------------------------------------------------------ engine

CHALLENGE = "Look at what you put on today. Was any of it chosen to be read?"
QUESTION = "When you say that, do you mean what I'm actually wearing right now?"


def test_a_clarifying_question_is_answered_not_judged():
    engine, client = make_engine(
        ["I meant what you actually put on this morning, not a hypothetical.\n\n"
         "So: was anything you are wearing today chosen with someone else in mind?"]
    )
    answer, pressed = engine.answer_challenge(
        CHALLENGE, QUESTION, form_id="inventory", theme="attention"
    )

    assert answer.grounded, "an explanation of the question must not be withheld"
    assert not pressed, "asking what something means is not a failed attempt"
    system = client.messages.calls[0]["system"][0]["text"]
    assert "asked what it means" in system, "wrong prompt was used to answer it"


def test_the_challenge_stays_open_after_a_clarification():
    """`pressed=False` is what keeps the press budget intact, so someone can
    ask what the question means and still get their full two attempts."""
    engine, _ = make_engine(["I meant your actual day. Which of it did you choose?"])
    _, pressed = engine.answer_challenge(
        CHALLENGE, QUESTION, form_id="inventory", theme="attention", press_count=0
    )
    assert pressed is False


def test_clarifying_does_not_become_a_hole_in_the_guarantee():
    """Citations are not REQUIRED here, but verification still runs.

    Relaxing 'must cite' must not relax 'may not invent'. A clarification that
    fabricates a passage id is still withheld.
    """
    # Both the first attempt and the repair round must fabricate, or the engine
    # simply repairs its way to a clean answer — which is the pipeline working,
    # not the hole this test is looking for.
    engine, _ = make_engine(
        [
            "I meant your actual day [[meditations:99.99]], as the Stoics held.",
            "I meant your actual day [[meditations:99.99]], as the Stoics held.",
        ]
    )
    answer, _ = engine.answer_challenge(
        CHALLENGE, QUESTION, form_id="inventory", theme="attention"
    )
    assert not answer.grounded, "a fabricated citation must still be rejected"
    assert answer.withheld_reason == "verification"


def test_a_clarification_without_any_citation_is_accepted():
    """The point of the relaxation: explaining your own wording is not a claim
    about Stoic thought, and should not have to pretend to be one."""
    engine, _ = make_engine(
        ["I meant the clothes you actually put on this morning, not an imagined "
         "outfit. Was any of it chosen so that someone else would read it a "
         "particular way, and if so, who was the audience you had in mind?"]
    )
    answer, _ = engine.answer_challenge(
        CHALLENGE, QUESTION, form_id="inventory", theme="attention"
    )
    assert answer.grounded
    assert answer.citations == []


def test_the_clarify_prompt_forbids_new_stoic_claims():
    assert "not make any new claim about what the Stoics taught" in (
        prompts.CHALLENGE_CLARIFY_SYSTEM
    )


def test_the_challenge_prompt_forbids_inventing_facts_about_the_person():
    """The root cause: the challenge asserted something it could not know."""
    assert "Assert nothing about their life" in prompts.CHALLENGE_SYSTEM
    assert "wearing" in prompts.CHALLENGE_SYSTEM, "keep the worked example"
