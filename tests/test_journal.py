"""The practice journal.

Everything else here is stateless. The daily challenge exists to encourage
acting rather than only reacting, and a practice you cannot look back on is not
one — so what was asked and what was answered is kept.

Two properties matter more than the rest and are tested first: it must never
cost someone an answer, and it must not live where an update would destroy it.
"""


import pytest

from stoic import config
from stoic.engine import StoicEngine
from stoic.journal import Journal
from tests.test_engine import FakeClient, make_settings
from tests.fixtures import build_fixture_store


@pytest.fixture
def journal(tmp_path):
    j = Journal.open(tmp_path / "journal.sqlite3")
    assert j is not None
    return j


# ------------------------------------------------------- where it lives

def test_the_journal_is_not_kept_inside_the_project():
    """The one file here that cannot be regenerated.

    The corpus is a build artefact: `make clean` deletes it and `make setup`
    rebuilds it in a second. Replacing the project folder is a normal way to
    update — someone downloading a fresh copy over the old one — and anything
    kept inside it goes with it. A journal cannot be rebuilt from anything.
    """
    assert config.REPO_ROOT not in config.DEFAULT_JOURNAL_PATH.parents
    assert config.DEFAULT_JOURNAL_PATH.is_absolute()


def test_it_can_be_moved_or_turned_off(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "_load_dotenv", lambda: None)
    monkeypatch.setenv("STOIC_JOURNAL_PATH", str(tmp_path / "elsewhere.sqlite3"))
    assert config.load_settings().journal_path == tmp_path / "elsewhere.sqlite3"

    monkeypatch.setenv("STOIC_JOURNAL", "off")
    assert config.load_settings().journal_path is None


# --------------------------------------------- never costs you an answer

def test_an_unwritable_path_does_not_raise():
    """A read-only home or a full disk must not stop the program working."""
    assert Journal.open("/proc/definitely/not/writable/journal.sqlite3") is None


def test_a_broken_journal_does_not_break_the_engine(tmp_path):
    """The property the whole design turns on: recording is best-effort."""
    j = Journal.open(tmp_path / "j.sqlite3")
    j.conn.close()          # the file is now unusable mid-session
    engine = StoicEngine(
        build_fixture_store(),
        make_settings(),
        client=FakeClient(["The disturbance is in the judgement [[discourses:1.25]]."]),
        journal=j,
    )
    answer = engine.counsel("someone insulted me")
    assert answer.grounded, "a dead journal must not cost the person their answer"


def test_the_engine_runs_with_no_journal_at_all():
    engine = StoicEngine(
        build_fixture_store(),
        make_settings(journal_path=None),
        client=FakeClient(["The disturbance is in the judgement [[discourses:1.25]]."]),
    )
    assert engine.journal is None
    assert engine.counsel("someone insulted me").grounded


# ------------------------------------------------------------ recording

def test_a_challenge_and_its_answer_are_kept(tmp_path):
    j = Journal.open(tmp_path / "j.sqlite3")
    engine = StoicEngine(
        build_fixture_store(),
        make_settings(),
        client=FakeClient(["That names a mood, not an action [[discourses:1.25]]."]),
        journal=j,
    )
    engine.answer_challenge(
        "Where did your attention actually go today?",
        "Three hours on my phone and I told myself it was research.",
        form_id="inventory",
        theme="attention",
    )
    entries = j.recent()
    assert len(entries) == 1
    e = entries[0]
    assert e.kind == "challenge"
    assert e.theme == "attention"
    assert e.form_id == "inventory"
    assert "three hours on my phone" in e.said.lower()
    assert "where did your attention" in e.asked.lower()
    assert e.reply


def test_the_passages_an_answer_rested_on_are_kept_too(tmp_path):
    """Looking back at what you were told is worth little without what it
    rested on."""
    j = Journal.open(tmp_path / "j.sqlite3")
    engine = StoicEngine(
        build_fixture_store(),
        make_settings(),
        client=FakeClient(["The disturbance is in the judgement you added [[discourses:1.25]]."]),
        journal=j,
    )
    answer = engine.counsel("someone insulted me and I am furious")
    assert answer.grounded
    kept = j.recent()[0]
    assert kept.kind == "counsel"
    assert kept.citations
    assert kept.citations[0]["reference"] == answer.citations[0]["reference"]


def test_a_withheld_answer_is_recorded_as_withheld(tmp_path):
    """Worth keeping, and worth marking: it says something about the model."""
    j = Journal.open(tmp_path / "j.sqlite3")
    engine = StoicEngine(
        build_fixture_store(),
        make_settings(),
        client=FakeClient(["The Stoics held this plainly, with no citation at all."] * 3),
        journal=j,
    )
    engine.counsel("does reputation matter")
    assert j.recent()[0].grounded is False


# -------------------------------------------------------------- reading

def test_earlier_entries_on_the_same_theme_can_be_found(journal):
    for said in ("phone all morning", "inbox before breakfast", "argued about money"):
        journal.record(
            kind="challenge",
            said=said,
            theme="attention" if "money" not in said else "possessions",
            form_id="inventory",
        )
    attention = journal.by_theme("attention")
    assert len(attention) == 2
    assert "inbox" in attention[0].said, "newest first"


def test_recent_pairings_are_reported_for_avoiding_repeats(journal):
    journal.record(kind="challenge", form_id="inventory", theme="attention")
    journal.record(kind="challenge", form_id="audit", theme="anger")
    journal.record(kind="counsel", theme="anger")     # not a challenge
    assert journal.recent_pairings() == [("audit", "anger"), ("inventory", "attention")]


def test_export_round_trips(journal):
    journal.record(kind="counsel", asked="q", reply="a", citations=[{"reference": "Meditations 4.7"}])
    import json
    out = json.loads(journal.export())
    assert out[0]["asked"] == "q"
    assert out[0]["citations"][0]["reference"] == "Meditations 4.7"


def test_entries_can_be_deleted(journal):
    first = journal.record(kind="counsel", asked="q")
    journal.record(kind="counsel", asked="r")
    assert journal.forget(first) is True
    assert journal.count() == 1
    assert journal.forget_all() == 1
    assert journal.count() == 0
