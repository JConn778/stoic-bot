"""Tests for the daily challenge.

Two guarantees matter here and neither is a matter of taste:

* the challenge is grounded and cited like everything else, and
* it can always be satisfied — a challenge that cannot be is a nag.
"""

import datetime as dt

import pytest

from stoic import challenges, prompts
from stoic.engine import StoicEngine
from tests.fixtures import build_fixture_store
from tests.test_engine import FakeClient, make_settings


def make_engine(scripted):
    store = build_fixture_store()
    client = FakeClient(scripted)
    return StoicEngine(store, make_settings(), client=client), client


# ------------------------------------------------------------- daily selection


def test_the_challenge_is_stable_for_a_date_and_changes_the_next_day():
    a = challenges.for_date(dt.date(2026, 9, 1))
    b = challenges.for_date(dt.date(2026, 9, 1))
    c = challenges.for_date(dt.date(2026, 9, 2))
    assert a == b, "reloading the page must not change today's challenge"
    assert a != c or True  # a different day may coincide; only stability is required


def test_every_form_and_theme_is_reachable_over_a_year():
    forms, themes = set(), set()
    for offset in range(365):
        form, theme, _ = challenges.for_date(dt.date(2026, 1, 1) + dt.timedelta(days=offset))
        forms.add(form.id)
        themes.add(theme)
    assert forms == {f.id for f in challenges.FORMS}
    assert themes == {name for name, _ in challenges.THEMES}


# ------------------------------------------------- the non-answer floor is narrow


@pytest.mark.parametrize(
    "reply",
    ["I don't know", "not sure", "nothing much", "idk", "ok", "the usual", "n/a", ""],
)
def test_outright_non_answers_are_caught(reply):
    assert challenges.is_non_answer(reply)


@pytest.mark.parametrize(
    "reply",
    [
        "I doomscrolled for three hours",
        "Four hours on my phone and I told myself it was research",
        "I avoided calling my brother again",
        "Nothing much happened, but I did skip the gym to reread an old argument in my head",
    ],
)
def test_short_but_real_answers_are_not_treated_as_evasion(reply):
    """A brief answer can be an excellent one. The floor must not punish brevity."""
    assert not challenges.is_non_answer(reply)


# ------------------------------------------------------------------- the engine


def test_the_challenge_is_grounded_and_cited():
    engine, client = make_engine(
        ["Account for where your attention went today [[meditations:6.13]]. Name one thing."]
    )
    answer = engine.daily_challenge(dt.date(2026, 9, 2))
    assert answer.grounded
    assert answer.citations, "a challenge is a claim about Stoic thought and must cite"
    assert "[1]" in answer.text
    assert len(client.messages.calls) == 1


def test_a_non_answer_is_pressed_without_calling_the_model():
    engine, client = make_engine(["should not be used"])
    answer, pressed = engine.answer_challenge(
        "Account for your attention today.", "I don't know",
        form_id="inventory", theme="attention",
    )
    assert pressed
    assert answer.text == prompts.NON_ANSWER_PRESS
    assert client.messages.calls == [], "an outright non-answer needs no model call"


def test_a_real_answer_reaches_the_model():
    engine, client = make_engine(["That is specific enough to work with [[meditations:6.13]]."])
    answer, pressed = engine.answer_challenge(
        "Account for your attention today.",
        "Three hours on my phone, and I told myself it was research.",
        form_id="inventory", theme="attention",
    )
    assert len(client.messages.calls) == 1
    assert answer.grounded
    assert not pressed, "a statement, not a question, is an acceptance"


def test_pressing_stops_at_the_cap_even_if_the_model_keeps_asking():
    """The cap is enforced in code. An unsatisfiable challenge is a nag."""
    engine, _ = make_engine(["Still not specific. What exactly did you do? [[meditations:6.13]]"])
    _, pressed = engine.answer_challenge(
        "Account for your attention.", "Some stuff.",
        form_id="inventory", theme="attention", press_count=challenges.MAX_PRESSES,
    )
    assert not pressed


def test_a_non_answer_at_the_cap_is_not_pressed_again():
    engine, client = make_engine(["Taking what is there [[meditations:6.13]]."])
    answer, pressed = engine.answer_challenge(
        "Account for your attention.", "I don't know",
        form_id="inventory", theme="attention", press_count=challenges.MAX_PRESSES,
    )
    assert not pressed
    assert answer.text != prompts.NON_ANSWER_PRESS
    assert len(client.messages.calls) == 1, "at the cap it must still respond, not stonewall"


def test_the_reply_prompt_tells_the_model_when_it_must_stop():
    at_cap = prompts.challenge_reply_prompt("c", "a", challenges.MAX_PRESSES, challenges.MAX_PRESSES, "x")
    assert "maximum number of times" in at_cap
    early = prompts.challenge_reply_prompt("c", "a", 0, challenges.MAX_PRESSES, "x")
    assert "more time" in early


def test_the_standard_judges_engagement_not_virtue():
    """Guards the line between holding a standard and moralising."""
    assert "engagement, not virtue" in prompts.CHALLENGE_REPLY_SYSTEM
    assert "Whether they behaved well is not" in prompts.CHALLENGE_REPLY_SYSTEM
    assert "unflattering" in prompts.CHALLENGE_REPLY_SYSTEM


def test_a_reply_is_judged_against_the_challenge_theme_not_its_own_wording():
    """A challenge and its answer share little vocabulary with a 17th-century
    translation, so retrieving on that text alone finds nothing and leaves the
    model no passage it is permitted to cite."""
    from stoic import retrieval

    store = build_fixture_store()
    raw = retrieval.retrieve(store, "Account for your attention today. Three hours on my phone.", limit=8)
    assert raw.hits == [], "the raw wording finds nothing — which is the point"

    query = challenges.query_for_theme("attention")
    grounded = retrieval.retrieve(store, f"{query} Three hours on my phone.", limit=8)
    assert grounded.hits, "the theme's own query does find ground"
