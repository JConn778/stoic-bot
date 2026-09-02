"""The journal read back: what was brought before, in the room.

Until now the journal only ever recorded. `by_theme` and `recent_pairings` were
written and called from nowhere, so a practice you could look at was a practice
nothing looked at. These are the tests for it being read.
"""

from __future__ import annotations

import datetime as dt

from stoic import citations, prompts
from stoic.engine import StoicEngine
from stoic.journal import Journal
from tests.fixtures import build_fixture_store
from tests.test_engine import FakeClient, make_settings


def journal_at(tmp_path) -> Journal:
    return Journal.open(tmp_path / "journal.sqlite3")


def engine_with(journal, scripted):
    """The engine and the fake model it talks to, so the prompt can be read."""
    client = FakeClient(scripted)
    engine = StoicEngine(
        build_fixture_store(), make_settings(), client=client, journal=journal
    )
    return engine, client


# ------------------------------------------------------------------- finding


def test_it_finds_the_evening_you_wrote_about_the_same_thing(tmp_path):
    journal = journal_at(tmp_path)
    journal.record(kind="challenge", theme="anger", asked="Where did your temper go today?",
                   said="I lost my temper with my brother again and blamed his tone.")
    journal.record(kind="counsel", asked="what should I read next", said="")

    found = journal.related("I am angry with my brother and it isn't fading")
    assert len(found) == 1
    assert "lost my temper" in found[0].said


def test_a_faint_overlap_is_not_dragged_in(tmp_path):
    """A weak match is worse than none: it invites the model to join two things
    that are not connected."""
    journal = journal_at(tmp_path)
    journal.record(kind="counsel", asked="Should I buy a house?", said="The mortgage worries me.")
    assert journal.related("my brother lost his temper with me") == []


def test_the_strongest_and_most_recent_come_first(tmp_path):
    journal = journal_at(tmp_path)
    journal.record(kind="counsel", asked="anger", said="anger temper brother argument")
    journal.record(kind="counsel", asked="anger again",
                   said="anger temper brother argument shouting evening")
    found = journal.related("anger temper brother argument shouting", limit=2)
    assert len(found) == 2
    assert "shouting" in found[0].said


def test_no_journal_is_simply_no_memory(tmp_path):
    engine, _ = engine_with(None, {"default": "You handed them your will [[discourses:1.1/1]]."})
    assert engine.counsel("someone insulted me and I am furious").grounded


# ------------------------------------------------------------------ in the prompt


def test_what_was_said_before_reaches_the_model(tmp_path):
    journal = journal_at(tmp_path)
    journal.record(kind="challenge", theme="anger", asked="Where did your temper go?",
                   said="I lost my temper with my brother and blamed his tone.")

    engine, client = engine_with(journal, {"default": "You handed them your will [[discourses:1.1/1]]."})
    # Different words entirely from the entry above; the same theme.
    engine.counsel("someone insulted me and I am furious")

    prompt = str(client.messages.calls[-1])
    # The block itself, not the rules about it - "EARLIER" alone appears in the
    # system prompt whether or not there is anything to show.
    assert "this person's own record of related days" in prompt
    assert "lost my temper with my brother" in prompt
    assert "nothing here may be cited" in prompt


def test_an_unrelated_question_carries_no_memory(tmp_path):
    journal = journal_at(tmp_path)
    journal.record(kind="counsel", asked="Should I buy a house?", said="The mortgage worries me.")

    engine, client = engine_with(journal, {"default": "You handed them your will [[discourses:1.1/1]]."})
    engine.counsel("someone insulted me and I am furious")
    assert "this person's own record" not in str(client.messages.calls[-1])
    assert "mortgage" not in str(client.messages.calls[-1])


def test_the_block_is_empty_when_there_is_nothing_to_show():
    assert prompts.earlier_block([]) == ""


# ------------------------------------------------- the guarantee is untouched


def test_quoting_the_person_back_is_not_a_failed_citation():
    """Without this the feature would break the app: their own sentence, in
    quotation marks, would be looked for in Epictetus and the answer withheld."""
    said = "I lost my temper with my brother and blamed his tone entirely"
    result = citations.validate(
        f'You wrote "{said}". What would it take to say that differently?',
        {},
        require_citations=False,
        also_quotable=[said],
    )
    assert result.ok


def test_the_journal_can_still_not_be_a_source_of_stoic_teaching():
    """The line that matters. Their words may be quoted; they may never become
    the basis of a claim about what the Stoics held."""
    said = "the Stoics thought anger was a kind of madness, I remember reading"
    result = citations.validate(
        "The Stoics held that anger is a kind of madness.",
        {},
        also_quotable=[said],
    )
    assert not result.ok
    assert any(v.kind == "uncited_claim" for v in result.violations)


def test_a_quotation_found_nowhere_still_fails():
    result = citations.validate(
        'He wrote "a sentence that exists in no passage and in no journal".',
        {},
        require_citations=False,
        also_quotable=["something else entirely that they once said"],
    )
    assert not result.ok
    assert any(v.kind == "unverified_quotation" for v in result.violations)


# ---------------------------------------------------------------- the challenge


def test_the_day_s_challenge_skips_what_was_answered_recently(tmp_path):
    from stoic import challenges

    journal = journal_at(tmp_path)
    engine, _ = engine_with(journal, {"default": "Account for it [[meditations:6.13]]."})

    day = dt.date(2026, 9, 2)
    form, theme, _query = challenges.for_date(day)
    journal.record(kind="challenge", form_id=form.id, theme=theme,
                   asked="the challenge", said="my answer")

    engine.daily_challenge(day)
    posed = challenges.for_date(day, recent=journal.recent_pairings())
    assert (posed[0].id, posed[1]) != (form.id, theme), "the same challenge came round again"


def test_a_broken_journal_costs_the_memory_and_nothing_else(tmp_path):
    """Reads that feed an answer swallow their errors, as writes do."""
    journal = journal_at(tmp_path)
    journal.record(kind="counsel", asked="anger temper brother", said="anger temper brother")
    journal.conn.close()

    assert journal.related("anger temper brother argument") == []
    assert journal.recent_pairings() == []

    engine, _ = engine_with(journal, {"default": "You handed them your will [[discourses:1.1/1]]."})
    assert engine.counsel("someone insulted me and I am furious").grounded
