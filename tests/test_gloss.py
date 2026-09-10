"""A plain-English reading aid beside a citation - and the one thing it must
never do, which is interpret the passage on the reader's behalf.
"""

from __future__ import annotations

from stoic import prompts, server
from stoic.engine import StoicEngine
from stoic.gloss import is_interpretive
from stoic.providers import ProviderError
from tests.fixtures import build_fixture_store
from tests.test_engine import make_settings


# --------------------------------------------------------------- the classifier


def test_a_faithful_restatement_is_not_flagged():
    """These are all just the passage's own idea in different words - the
    ordinary case, and the one the classifier must not get in the way of."""
    restatements = [
        "A person who is not troubled by an event is troubled instead by his "
        "judgement about it, and can remove the second without controlling the first.",
        "Whatever happens to you was already part of the pattern of things "
        "from the beginning.",
        "When you are wronged, remember that the one who wrongs you has "
        "harmed only himself, not you.",
        "Anger promises a kind of satisfaction it never actually delivers.",
    ]
    for text in restatements:
        assert not is_interpretive(text), text


def test_interpreting_it_for_the_reader_is_flagged():
    """The specific failure mode this exists to catch: teaching a lesson to a
    modern reader instead of restating what the passage says."""
    drifted = [
        "This means you should try applying this next time you feel angry at work.",
        "Think of it like when you are stuck in traffic - the lesson here is patience.",
        "In today's world, you can use this by remembering to breathe before you react.",
        "For example, imagine you are passed over for a promotion you deserved.",
        "You should try this in your own life the next time you feel slighted.",
    ]
    for text in drifted:
        assert is_interpretive(text), text


# ------------------------------------------------------------------- the engine


class FakeCompleter:
    """A provider whose replies are scripted in order, for exact control over
    what the repair loop sees on each attempt."""

    name = "local"

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete(self, system, messages, *, effort="high"):
        self.calls.append({"system": system, "messages": list(messages), "effort": effort})
        return self.replies[len(self.calls) - 1]


class ExplodingCompleter:
    name = "local"

    def complete(self, system, messages, *, effort="high"):
        raise ProviderError("the model is unreachable")


def engine_with(provider, **settings_overrides):
    return StoicEngine(build_fixture_store(), make_settings(**settings_overrides), provider=provider)


def test_no_such_passage_is_answered_without_calling_the_model():
    provider = FakeCompleter(["should never be reached"])
    engine = engine_with(provider)
    assert engine.gloss("nonsense:1") is None
    assert provider.calls == [], "the model must not be asked about a passage that doesn't exist"


def test_a_faithful_restatement_is_returned_as_is():
    provider = FakeCompleter(["Removing the judgement removes the harm along with it."])
    engine = engine_with(provider)
    assert engine.gloss("meditations:4.7") == "Removing the judgement removes the harm along with it."
    assert len(provider.calls) == 1
    assert provider.calls[0]["system"] == prompts.GLOSS_SYSTEM


def test_the_passage_itself_is_what_gets_sent_not_a_summary_of_it():
    store = build_fixture_store()
    provider = FakeCompleter(["a restatement"])
    engine = StoicEngine(store, make_settings(), provider=provider)
    engine.gloss("meditations:4.7")
    sent = provider.calls[0]["messages"][-1]["content"]
    assert store.get("meditations:4.7").text in sent


def test_a_drift_into_interpretation_is_sent_back_for_another_try():
    provider = FakeCompleter([
        "This means you should try applying this next time you feel judged.",
        "The judgement is what causes the harm, not the event itself.",
    ])
    engine = engine_with(provider)
    result = engine.gloss("meditations:4.7")
    assert result == "The judgement is what causes the harm, not the event itself."
    assert len(provider.calls) == 2
    # The repair instruction actually reached the model, not just a retry
    # with the same prompt.
    assert "drifted" in provider.calls[1]["messages"][-1]["content"]


def test_repeated_drift_exhausts_attempts_and_is_withheld():
    """Never shown a gloss that keeps failing to just restate the passage -
    silence is preferable to advice presented as a translation."""
    provider = FakeCompleter([
        "You should apply this next time you feel judged.",
        "In today's world, you can use this to feel better about it.",
    ])
    engine = engine_with(provider, repair_attempts=1)
    assert engine.gloss("meditations:4.7") is None
    assert len(provider.calls) == 2  # attempts (1) + the first try


def test_an_empty_reply_is_treated_the_same_as_a_bad_one():
    provider = FakeCompleter(["   ", "  \n  "])
    engine = engine_with(provider, repair_attempts=1)
    assert engine.gloss("meditations:4.7") is None


def test_an_unreachable_backend_is_withheld_not_raised():
    engine = engine_with(ExplodingCompleter())
    assert engine.gloss("meditations:4.7") is None


def test_the_gloss_is_not_quoted_back_as_a_new_citation():
    """It is prose returned as a plain string - nothing here renders it with
    citation markers or runs it through the citation validator, because it
    is not a new claim, it is a restatement of one already verified."""
    provider = FakeCompleter(["A restatement with no markers of any kind."])
    engine = engine_with(provider)
    result = engine.gloss("meditations:4.7")
    assert "[[" not in result and "]]" not in result


# ------------------------------------------------------------------ the server


class _StubEngine:
    def __init__(self, value):
        self.value = value
        self.asked = None

    def gloss(self, passage_id):
        self.asked = passage_id
        return self.value


def test_the_endpoint_returns_what_the_engine_produces(client, monkeypatch):
    stub = _StubEngine("Removing the judgement removes the harm too.")
    monkeypatch.setattr(server, "_engine", stub)
    body = client.get("/api/gloss/meditations:4.7").json()
    assert body == {"gloss": "Removing the judgement removes the harm too."}
    assert stub.asked == "meditations:4.7"


def test_the_endpoint_is_null_when_the_engine_has_nothing(client, monkeypatch):
    monkeypatch.setattr(server, "_engine", _StubEngine(None))
    assert client.get("/api/gloss/meditations:4.7").json() == {"gloss": None}


def test_the_endpoint_is_null_with_no_engine_at_all(client, monkeypatch):
    """Corpus failed to load, or the model backend never started: the reading
    aid is simply absent, not a 500 the reader has to make sense of."""
    monkeypatch.setattr(server, "_engine", None)
    response = client.get("/api/gloss/meditations:4.7")
    assert response.status_code == 200
    assert response.json() == {"gloss": None}
