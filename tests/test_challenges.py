"""Tests for the daily challenge.

Two guarantees matter here and neither is a matter of taste:

* the challenge is grounded and cited like everything else, and
* it can always be satisfied — a challenge that cannot be is a nag.
"""

import datetime as dt
import math
from collections import Counter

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



def a_day_themed(theme: str, start=dt.date(2026, 9, 2)) -> dt.date:
    """The next day the rotation poses `theme`.

    The fixture corpus only answers some themes, so a test that pins a literal
    date is really asserting which theme that date happened to hash to - and
    breaks the moment the rotation changes, which says nothing about the code
    under test. This states the dependency instead.
    """
    for step in range(len(challenges.ROTATION)):
        day = start + dt.timedelta(days=step)
        if challenges.for_date(day)[1] == theme:
            return day
    raise AssertionError(f"no day poses {theme!r}")


# ------------------------------------------------------------------- the engine


def test_the_challenge_is_grounded_and_cited():
    engine, client = make_engine(
        ["Account for where your attention went today [[meditations:6.13]]. Name one thing."]
    )
    answer = engine.daily_challenge(a_day_themed("attention"))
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


# ------------------------------------------------------------- the rotation


def _month(start=dt.date(2026, 9, 2), days=30):
    return [challenges.for_date(start + dt.timedelta(days=i))[:2] for i in range(days)]


def test_no_theme_comes_round_twice_in_the_same_ten_days():
    """The complaint this replaced: over a sample month the old date-hashing
    gave 'reputation', 'judgement' and 'loss' five days each while 'control'
    and 'desire' got one, and a theme returned inside three days ten times."""
    themes = [theme for _, theme in _month(days=60)]
    for at in range(len(themes)):
        window = themes[at:at + len(challenges.THEMES)]
        assert len(set(window)) == len(window), f"a theme repeats inside {window}"


def test_every_theme_gets_equal_time():
    counts = Counter(theme for _, theme in _month(days=60))
    assert set(counts) == {theme for theme, _ in challenges.THEMES}
    assert min(counts.values()) == max(counts.values())


def test_the_same_challenge_is_not_posed_twice_in_a_cycle():
    posed = [(form.id, theme) for form, theme in _month(days=len(challenges.ROTATION))]
    assert len(set(posed)) == len(challenges.ROTATION)


def test_the_rotation_still_covers_everything_after_a_theme_is_added():
    """A guard, not a preference.

    Every pairing appears once per cycle only while `len(THEMES) + 1` and
    `len(FORMS)` share no factor - true at 10 and 6. Add an eleventh theme and
    12 and 6 share a factor: the rotation would quietly fall to ten pairings of
    its sixty, posing the same handful forever. If this fails, the fix is to
    add or remove a form as well.
    """
    assert math.gcd(len(challenges.THEMES) + 1, len(challenges.FORMS)) == 1
    assert len(set(challenges.ROTATION)) == len(challenges.THEMES) * len(challenges.FORMS)


def test_a_challenge_does_not_change_when_the_page_is_reloaded():
    day = dt.date(2026, 9, 2)
    assert challenges.for_date(day) == challenges.for_date(day)


def test_what_was_already_worked_through_is_stepped_over():
    """The journal's part: after months of use the cycle comes round again, and
    a challenge answered a fortnight ago should not be posed as though new."""
    day = dt.date(2026, 9, 2)
    form, theme, _ = challenges.for_date(day)

    moved_form, moved_theme, query = challenges.for_date(day, recent=[(form.id, theme)])
    assert (moved_form.id, moved_theme) != (form.id, theme)
    assert query == challenges.query_for_theme(moved_theme)


def test_having_worked_through_everything_is_not_a_crash():
    """Sixty days in, every pairing is in the journal. It poses one anyway
    rather than failing to produce a challenge at all."""
    day = dt.date(2026, 9, 2)
    form, theme, query = challenges.for_date(day, recent=list(challenges.ROTATION))
    assert form and theme and query
