from pathlib import Path
from types import SimpleNamespace

from stoic import prompts
from stoic.config import Settings
from stoic.engine import StoicEngine, Turn
from tests.fixtures import build_fixture_store


class FakeBlock:
    def __init__(self, text):
        self.type = "text"
        self.text = text


class FakeResponse:
    def __init__(self, text):
        self.content = [FakeBlock(text)]
        self.stop_reason = "end_turn"


class FakeMessages:
    """Replays scripted completions and records what it was asked."""

    def __init__(self, scripted):
        self.scripted = list(scripted)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        text = self.scripted.pop(0) if self.scripted else "No answer."
        return FakeResponse(text)


class FakeClient:
    def __init__(self, scripted):
        self.messages = FakeMessages(scripted)
        self.beta = SimpleNamespace(messages=self.messages)


def make_settings() -> Settings:
    return Settings(
        corpus_path=Path("unused.sqlite3"),
        model="claude-opus-5",
        api_key="test",
        host="127.0.0.1",
        port=8000,
        passages_per_query=8,
        council_passages_per_voice=5,
        relevance_floor=0.8,
    )


def make_engine(scripted):
    store = build_fixture_store()
    client = FakeClient(scripted)
    return StoicEngine(store, make_settings(), client=client), client


def test_counsel_returns_a_grounded_answer_with_numbered_citations():
    engine, client = make_engine(
        ["The disturbance is in the judgement you added [[enchiridion:5]]."]
    )
    answer = engine.counsel("someone insulted me and I am furious")

    assert answer.grounded
    assert "[1]" in answer.text and "[[" not in answer.text
    assert len(answer.citations) == 1
    assert answer.citations[0]["reference"] == "Enchiridion 5"
    assert answer.citations[0]["source_url"].startswith("https://")
    assert len(client.messages.calls) == 1


def test_a_fabricated_citation_triggers_one_repair_round():
    engine, client = make_engine(
        [
            "Seneca settles this [[letters:999]].",
            "The disturbance is added by you [[enchiridion:5]].",
        ]
    )
    answer = engine.counsel("someone insulted me and I am furious")

    assert answer.grounded
    assert len(client.messages.calls) == 2, "should have asked for a correction"
    repair_turn = client.messages.calls[1]["messages"][-1]
    assert repair_turn["role"] == "user"
    assert "letters:999" in repair_turn["content"]
    assert "[1]" in answer.text


def test_repeated_failure_withholds_the_answer_entirely():
    engine, client = make_engine(
        [
            "Seneca settles this [[letters:999]].",
            "Marcus settles this instead [[meditations:99.9]].",
        ]
    )
    answer = engine.counsel("someone insulted me and I am furious")

    assert not answer.grounded
    assert answer.text == prompts.VERIFICATION_FAILED_MESSAGE
    assert answer.citations == []
    assert answer.notes, "the reason should be recorded"


def test_no_matching_passage_skips_the_model_entirely():
    engine, client = make_engine(["this should never be used"])
    answer = engine.counsel("kubernetes ingress controller tail latency")

    assert answer.text == prompts.NO_MATERIAL_MESSAGE
    assert client.messages.calls == [], "must not call the model with no sources"


def test_history_is_passed_through_to_the_model():
    engine, client = make_engine(["Grounded [[enchiridion:5]]."])
    engine.counsel(
        "and what about the anger itself",
        history=[Turn("user", "earlier question"), Turn("assistant", "earlier answer")],
    )
    messages = client.messages.calls[0]["messages"]
    assert messages[0]["content"] == "earlier question"
    assert messages[1]["content"] == "earlier answer"
    assert messages[-1]["role"] == "user"


def test_council_restricts_each_philosopher_to_their_own_works():
    engine, client = make_engine(
        [
            "You handed them your will [[discourses:1.1/1]].",
            "Guard the hours [[letters:1]].",
            "Remove the judgement [[meditations:4.7]].",
            "They converge on the judgement [[meditations:4.7]].",
        ]
    )
    result = engine.council("time is slipping away and I am angry about it")

    speakers = {v.speaker for v in result.voices}
    assert speakers == {"Epictetus", "Seneca", "Marcus Aurelius"}
    assert all(v.grounded for v in result.voices)

    # The decisive check: no persona was shown another philosopher's passages.
    by_system = {}
    for call in client.messages.calls:
        system_text = call["system"][0]["text"]
        sources = call["messages"][-1]["content"]
        for name, prefix in (
            ("Epictetus", ("discourses:", "enchiridion:")),
            ("Seneca", ("letters:",)),
            ("Marcus Aurelius", ("meditations:",)),
        ):
            if system_text.startswith(f"You are {name},"):
                by_system.setdefault(name, []).append((sources, prefix))

    assert by_system, "expected persona calls"
    for name, entries in by_system.items():
        for sources, allowed_prefixes in entries:
            for other in ("discourses:", "enchiridion:", "letters:", "meditations:"):
                if other not in allowed_prefixes:
                    assert f"[[{other}" not in sources, (
                        f"{name} was shown {other} passages"
                    )


def test_council_produces_a_closing_synthesis():
    engine, _ = make_engine(
        [
            "You handed them your will [[discourses:1.1/1]].",
            "Guard the hours [[letters:1]].",
            "Remove the judgement [[meditations:4.7]].",
            "They converge on the judgement [[meditations:4.7]].",
        ]
    )
    result = engine.council("time is slipping away and I am angry about it")
    assert result.synthesis is not None
    assert result.synthesis.speaker == "The room"
    assert result.synthesis.grounded


def test_council_streams_each_voice_as_it_lands():
    engine, _ = make_engine(
        [
            "You handed them your will [[discourses:1.1/1]].",
            "Guard the hours [[letters:1]].",
            "Remove the judgement [[meditations:4.7]].",
            "They converge [[meditations:4.7]].",
        ]
    )
    seen = []
    engine.council("time is slipping away and I am angry", on_voice=seen.append)
    assert len(seen) == 3
    assert all(a.text for a in seen)


def test_prompt_is_cached_and_uses_adaptive_thinking():
    engine, client = make_engine(["Grounded [[enchiridion:5]]."])
    engine.counsel("someone insulted me")
    call = client.messages.calls[0]
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert call["thinking"] == {"type": "adaptive"}
    assert call["model"] == "claude-opus-5"
    assert "temperature" not in call
