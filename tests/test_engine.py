from pathlib import Path
import threading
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
    """Replays scripted completions and records what it was asked.

    Council voices are generated on separate threads, so a plain list popped
    per call assigns replies to whichever persona happens to arrive first. That
    is a race, and it made these tests flaky. Pass a dict keyed by a fragment of
    the system prompt to bind a reply to a specific speaker; list mode remains
    for single-call tests and pops under a lock.
    """

    def __init__(self, scripted):
        self.routed = dict(scripted) if isinstance(scripted, dict) else None
        self.scripted = None if self.routed else list(scripted)
        self.calls = []
        self._lock = threading.Lock()

    def create(self, **kwargs):
        system = kwargs["system"][0]["text"]
        with self._lock:
            self.calls.append(kwargs)
            if self.routed is not None:
                text = next(
                    (v for k, v in self.routed.items() if k in system),
                    self.routed.get("default", "No answer."),
                )
            else:
                text = self.scripted.pop(0) if self.scripted else "No answer."
        return FakeResponse(text)


class FakeClient:
    def __init__(self, scripted):
        self.messages = FakeMessages(scripted)
        self.beta = SimpleNamespace(messages=self.messages)


# Council replies keyed to their speaker, so parallel generation is
# deterministic regardless of thread scheduling.
COUNCIL_SCRIPT = {
    "You are Epictetus,": "You handed them your will [[discourses:1.1/1]].",
    "You are Marcus Aurelius,": "Remove the judgement [[meditations:4.7]].",
    # Seneca speaks now that the Dialogues are in the corpus. Before them he
    # was catalogued with no works and so was silently skipped.
    "You are Seneca,": "Anger promises more than it pays [[seneca_anger:1.1]].",
    "You are moderating": "They converge on the judgement [[meditations:4.7]].",
}


def make_settings(**overrides) -> Settings:
    defaults = dict(
        corpus_path=Path("unused.sqlite3"),
        # No journal by default. A test must never read or write the real one:
        # it is the only file here that cannot be regenerated.
        journal_path=None,
        # No microphone either: a test must not depend on whether a speech
        # model happens to be installed on the machine running it.
        whisper_model=None,
        provider="anthropic",
        model="claude-opus-5",
        base_url="http://localhost:11434/v1",
        api_key="test",
        request_timeout=120,
        host="127.0.0.1",
        port=8000,
        passages_per_query=8,
        council_passages_per_voice=5,
        relevance_floor=0.8,
        repair_attempts=1,
        max_parallel_voices=3,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def make_engine(scripted):
    store = build_fixture_store()
    client = FakeClient(scripted)
    return StoicEngine(store, make_settings(), client=client), client


def test_counsel_returns_a_grounded_answer_with_numbered_citations():
    engine, client = make_engine(
        ["The disturbance is in the judgement you added [[discourses:1.25]]."]
    )
    answer = engine.counsel("someone insulted me and I am furious")

    assert answer.grounded
    assert "[1]" in answer.text and "[[" not in answer.text
    assert len(answer.citations) == 1
    assert answer.citations[0]["reference"] == "Discourses 1.25"
    assert answer.citations[0]["source_url"].startswith("https://")
    assert len(client.messages.calls) == 1


def test_a_fabricated_citation_triggers_one_repair_round():
    engine, client = make_engine(
        [
            "Seneca settles this [[letters:999]].",
            "The disturbance is added by you [[discourses:1.25]].",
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
    engine, client = make_engine(["Grounded [[discourses:1.25]]."])
    engine.counsel(
        "and what about the anger itself",
        history=[Turn("user", "earlier question"), Turn("assistant", "earlier answer")],
    )
    messages = client.messages.calls[0]["messages"]
    assert messages[0]["content"] == "earlier question"
    assert messages[1]["content"] == "earlier answer"
    assert messages[-1]["role"] == "user"


def test_council_restricts_each_philosopher_to_their_own_works():
    engine, client = make_engine(COUNCIL_SCRIPT)
    result = engine.council("time is slipping away and I am angry about it")

    speakers = {v.speaker for v in result.voices}
    # Seneca has no works in the corpus, so he cannot speak.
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
    engine, _ = make_engine(COUNCIL_SCRIPT)
    result = engine.council("time is slipping away and I am angry about it")
    assert result.synthesis is not None
    assert result.synthesis.speaker == "The room"
    assert result.synthesis.grounded


def test_council_streams_each_voice_as_it_lands():
    engine, _ = make_engine(COUNCIL_SCRIPT)
    seen = []
    engine.council("time is slipping away and I am angry", on_voice=seen.append)
    assert len(seen) == 3
    assert all(a.text for a in seen)


def test_prompt_is_cached_and_uses_adaptive_thinking():
    engine, client = make_engine(["Grounded [[discourses:1.25]]."])
    engine.counsel("someone insulted me")
    call = client.messages.calls[0]
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert call["thinking"] == {"type": "adaptive"}
    assert call["model"] == "claude-opus-5"
    assert "temperature" not in call


# ------------------------------------------------------- running on a local model
# The case that matters for anyone who does not want to pay: a smaller model
# produces sloppier output, and the verifier is what makes that safe.


def _local_engine(replies, calls):
    import json

    from stoic.providers.openai_compatible import OpenAICompatibleProvider
    from tests.test_providers import FakeResponse

    settings = make_settings(
        provider="local", model="llama3.1:8b", api_key=None, repair_attempts=2
    )

    def opener(request, timeout):
        calls.append(json.loads(request.data.decode("utf-8")))
        return FakeResponse({"choices": [{"message": {"content": replies[len(calls) - 1]}}]})

    provider = OpenAICompatibleProvider(settings, opener=opener)
    return StoicEngine(build_fixture_store(), settings, provider=provider)


def test_a_local_model_gets_corrected_and_then_succeeds():
    calls = []
    engine = _local_engine(
        [
            # Right reference, wrong brackets, plus one invented citation.
            "The disturbance is yours [discourses:1.25]. Seneca agrees [letters:412].",
            "The disturbance is the judgement you added [discourses:1.25].",
        ],
        calls,
    )
    answer = engine.counsel("someone insulted me and I am furious")

    assert len(calls) == 2, "the first draft should have been sent back"
    assert "letters:412" in calls[1]["messages"][-1]["content"]
    assert answer.grounded
    assert answer.text == "The disturbance is the judgement you added [1]."
    assert answer.citations[0]["reference"] == "Discourses 1.25"


def test_sloppy_but_honest_local_output_is_accepted_without_a_retry():
    calls = []
    engine = _local_engine(
        ["The disturbance is the judgement you added [discourses:1.25]."], calls
    )
    answer = engine.counsel("someone insulted me and I am furious")

    assert len(calls) == 1, "correct citations in loose syntax need no repair round"
    assert answer.grounded
    assert "[1]" in answer.text


def test_a_local_model_that_keeps_fabricating_is_withheld():
    calls = []
    engine = _local_engine(
        [
            "Seneca settles it [letters:412].",
            "Then Marcus settles it [meditations:99.9].",
            "Or perhaps [letters:999].",
        ],
        calls,
    )
    answer = engine.counsel("someone insulted me and I am furious")

    assert not answer.grounded
    assert answer.text == prompts.VERIFICATION_FAILED_MESSAGE
    assert answer.citations == []


def test_an_unreachable_local_server_is_reported_not_crashed():
    import urllib.error

    from stoic.providers.openai_compatible import OpenAICompatibleProvider

    settings = make_settings(provider="local", model="llama3.1:8b", api_key=None)

    def opener(request, timeout):
        raise urllib.error.URLError(ConnectionRefusedError("Connection refused"))

    engine = StoicEngine(
        build_fixture_store(), settings, provider=OpenAICompatibleProvider(settings, opener=opener)
    )
    answer = engine.counsel("someone insulted me and I am furious")

    assert not answer.grounded
    assert "ollama serve" in answer.text


def test_council_voices_run_one_at_a_time_on_a_local_model():
    """One local server gains nothing from concurrency and may thrash."""
    settings = make_settings(provider="local", max_parallel_voices=1)
    engine = StoicEngine(
        build_fixture_store(),
        settings,
        client=FakeClient(COUNCIL_SCRIPT),
    )
    result = engine.council("time is slipping away and I am angry")
    # Sequential execution makes the scripted order deterministic.
    assert [v.speaker for v in result.voices] == ["Epictetus", "Seneca", "Marcus Aurelius"]
    assert all(v.grounded for v in result.voices)


# --------------------------------------------------------------- ending a talk
# Stoic-bot can stop. It should do so when the work is done, or when the texts
# have nothing further and restating that in gentler words would just be
# padding — but a single philosopher must not end the room for everyone.


def test_counsel_can_end_the_conversation():
    engine, _ = make_engine(
        ["That is what the passage supports, and I have nothing further "
         "[[discourses:1.25]].\n\n[[END]]"]
    )
    answer = engine.counsel("someone insulted me and I am furious")

    assert answer.closed
    assert answer.grounded
    assert "[[END]]" not in answer.text
    assert "END" not in answer.text.split()[-1], "the sentinel must not be shown"
    assert answer.as_dict()["closed"] is True


def test_an_ordinary_answer_does_not_end_the_conversation():
    engine, _ = make_engine(["The disturbance is the judgement [[discourses:1.25]]."])
    answer = engine.counsel("someone insulted me and I am furious")
    assert not answer.closed
    assert answer.as_dict()["closed"] is False


def test_one_philosopher_cannot_end_the_room():
    """The sentinel is stripped from a persona's turn but does not close."""
    script = dict(COUNCIL_SCRIPT)
    script["You are Epictetus,"] = "You handed them your will [[discourses:1.1/1]].\n\n[[END]]"
    engine, _ = make_engine(script)
    result = engine.council("time is slipping away and I am angry about it")

    epictetus = next(v for v in result.voices if v.speaker == "Epictetus")
    assert not epictetus.closed, "a single voice must not end the room"
    assert "[[END]]" not in epictetus.text, "the sentinel is still stripped"
    assert not result.closed


def test_the_moderator_can_end_the_room():
    script = dict(COUNCIL_SCRIPT)
    script["You are moderating"] = "They converge [[meditations:4.7]].\n\n[[END]]"
    engine, _ = make_engine(script)
    result = engine.council("time is slipping away and I am angry about it")

    assert result.synthesis.closed
    assert result.closed
    assert "[[END]]" not in result.synthesis.text
    assert result.as_dict()["closed"] is True


def test_the_closing_sentinel_survives_a_repair_round():
    """A draft that fails verification and then closes still closes."""
    engine, client = make_engine(
        [
            "Seneca settles it [[letters:999]].\n\n[[END]]",
            "I can support this much and no more [[discourses:1.25]].\n\n[[END]]",
        ]
    )
    answer = engine.counsel("someone insulted me and I am furious")
    assert len(client.messages.calls) == 2
    assert answer.grounded and answer.closed


def test_the_first_time_the_texts_do_not_reach_it_stays_open():
    engine, client = make_engine(["unused"])
    answer = engine.counsel("kubernetes ingress controller tail latency")
    assert answer.text == prompts.NO_MATERIAL_MESSAGE
    assert not answer.closed
    assert client.messages.calls == []


def test_hitting_the_same_wall_twice_ends_the_conversation():
    """Restating "I can't ground that" in gentler words would be padding."""
    engine, client = make_engine(["unused"])
    answer = engine.counsel(
        "what about kubernetes though",
        history=[
            Turn("user", "kubernetes ingress controller"),
            Turn("assistant", prompts.NO_MATERIAL_MESSAGE),
        ],
    )
    assert answer.closed
    assert answer.text == prompts.NO_MATERIAL_CLOSING
    assert answer.text != prompts.NO_MATERIAL_MESSAGE, "must not simply repeat itself"
    assert client.messages.calls == [], "still no reason to call the model"


def test_a_productive_conversation_is_unaffected_by_an_earlier_miss():
    engine, _ = make_engine(["The disturbance is the judgement [[discourses:1.25]]."])
    answer = engine.counsel(
        "someone insulted me and I am furious",
        history=[
            Turn("user", "kubernetes"),
            Turn("assistant", prompts.NO_MATERIAL_MESSAGE),
        ],
    )
    assert answer.grounded
    assert not answer.closed, "a miss earlier must not close a turn that lands"


def test_a_backend_outage_is_not_reported_as_a_citation_failure():
    """The interface shows a different message for each; conflating them sent
    the reader to debug the wrong thing."""
    import urllib.error

    from stoic.providers.openai_compatible import OpenAICompatibleProvider

    settings = make_settings(provider="local", model="llama3.1:8b", api_key=None)

    def refused(request, timeout):
        raise urllib.error.URLError(ConnectionRefusedError("Connection refused"))

    engine = StoicEngine(
        build_fixture_store(), settings,
        provider=OpenAICompatibleProvider(settings, opener=refused),
    )
    answer = engine.counsel("someone insulted me and I am furious")
    assert not answer.grounded
    assert answer.withheld_reason == "backend"
    assert answer.as_dict()["withheld_reason"] == "backend"


def test_a_failed_verification_is_labelled_as_such():
    engine, _ = make_engine(
        ["Seneca settles it [[letters:999]].", "Marcus settles it [[meditations:99.9]]."]
    )
    answer = engine.counsel("someone insulted me and I am furious")
    assert not answer.grounded
    assert answer.withheld_reason == "verification"


def test_a_good_answer_carries_no_withheld_reason():
    engine, _ = make_engine(["The disturbance is the judgement [[discourses:1.25]]."])
    answer = engine.counsel("someone insulted me and I am furious")
    assert answer.grounded
    assert answer.withheld_reason is None
