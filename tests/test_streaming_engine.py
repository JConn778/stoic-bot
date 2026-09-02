"""Answering a paragraph at a time, without loosening what is guaranteed.

The claim these tests exist to hold: a paragraph checked on its own gets the
same verdict it would get inside the whole answer, and nothing that fails is
ever handed over. The speed is the feature; the guarantee is the point.
"""

from __future__ import annotations

import pytest

from stoic.engine import StoicEngine
from stoic.providers import ProviderError
from tests.fixtures import build_fixture_store
from tests.test_engine import make_settings


class StreamingProvider:
    """A provider that emits a scripted answer in small pieces."""

    name = "local"

    def __init__(self, text, *, chunk=9, fail_after=None, whole=None):
        self.text = text
        self.chunk = chunk
        self.fail_after = fail_after
        self.whole = whole if whole is not None else text
        self.streamed = False
        self.completed = False

    def stream(self, system, messages, *, effort="high"):
        self.streamed = True
        sent = 0
        for at in range(0, len(self.text), self.chunk):
            piece = self.text[at:at + self.chunk]
            sent += len(piece)
            if self.fail_after is not None and sent >= self.fail_after:
                raise ProviderError("the model went away mid-answer")
            yield piece

    def complete(self, system, messages, *, effort="high"):
        self.completed = True
        return self.whole


def engine_for(provider):
    return StoicEngine(build_fixture_store(), make_settings(), provider=provider)


GOOD = (
    "You handed them your will [[discourses:1.1/1]].\n\n"
    "The disturbance is the judgement you added [[discourses:1.25]].\n\n"
    "What would be left if you dropped it?"
)


def run(provider, question="someone insulted me and I am furious"):
    seen = []
    answer = engine_for(provider).counsel(
        question, on_paragraph=lambda text, cites: seen.append((text, list(cites)))
    )
    return answer, seen


def test_each_paragraph_arrives_as_it_is_written():
    provider = StreamingProvider(GOOD)
    answer, seen = run(provider)

    assert provider.streamed and not provider.completed
    assert len(seen) == 3
    assert answer.grounded
    # What was handed over, in order, is exactly the answer.
    assert "\n\n".join(text for text, _ in seen) == answer.text


def test_citation_numbers_keep_counting_across_paragraphs():
    """Rendered separately, the second passage cited must still be [2]."""
    _, seen = run(StreamingProvider(GOOD))
    assert "[1]" in seen[0][0]
    assert "[2]" in seen[1][0]
    # And the running list grows rather than restarting at one each time.
    assert [c["n"] for c in seen[0][1]] == [1]
    assert [c["n"] for c in seen[1][1]] == [1, 2]


def test_a_paragraph_that_fails_checking_is_never_handed_over():
    """The second paragraph invents a passage. It must not appear, and the
    first - which was verified - must still stand."""
    provider = StreamingProvider(
        "You handed them your will [[discourses:1.1/1]].\n\n"
        "Marcus says the opposite [[meditations:99.99]].\n\n"
        "And a third thought."
    )
    answer, seen = run(provider)

    spoken = " ".join(text for text, _ in seen)
    assert "99.99" not in spoken and "99.99" not in answer.text
    assert "the opposite" not in spoken
    assert "handed them your will" in spoken
    assert "a third thought" not in spoken       # everything after stops too
    assert "could not trace it to a passage" in answer.text
    assert answer.notes                          # why, for the log


def test_an_uncited_doctrinal_claim_is_caught_mid_stream_too():
    """The rule is per claim, and streaming does not get to skip it."""
    provider = StreamingProvider(
        "You handed them your will [[discourses:1.1/1]].\n\n"
        "The Stoics held that reputation is nothing to you.\n\n"
    )
    answer, seen = run(provider)
    assert len(seen) == 2                        # the good one, then the note
    assert "reputation is nothing" not in answer.text


def test_a_quotation_split_across_paragraphs_is_still_checked():
    """This is the hole streaming would otherwise open: an unclosed quotation is
    not a quotation, so checked half by half it would be checked not at all."""
    provider = StreamingProvider(
        'Consider this [[discourses:1.1/1]]. He wrote "a line that is\n\n'
        'certainly not in the corpus" and it matters.\n\n'
    )
    answer, seen = run(provider)
    assert "certainly not in the corpus" not in answer.text
    assert not seen or "certainly not" not in seen[0][0]


def test_a_first_paragraph_that_fails_falls_back_to_the_repair_round():
    """Nothing has been shown yet, so the older path - regenerate and try again -
    is still available and still better."""
    provider = StreamingProvider(
        "Marcus says whatever I like [[meditations:99.99]].\n\n",
        whole="The disturbance is the judgement you added [[discourses:1.25]].",
    )
    answer, seen = run(provider)

    assert provider.streamed and provider.completed
    assert seen == []                            # nothing was handed over
    assert answer.grounded
    assert "judgement you added" in answer.text


def test_a_backend_that_dies_mid_answer_keeps_what_was_verified():
    provider = StreamingProvider(GOOD, fail_after=60)
    answer, seen = run(provider)
    assert seen, "the verified opening was lost"
    assert answer.grounded
    assert "handed them your will" in answer.text


def test_a_backend_that_dies_before_a_word_falls_back():
    provider = StreamingProvider(GOOD, fail_after=1, whole=GOOD)
    answer, seen = run(provider)
    assert seen == []
    assert provider.completed
    assert answer.grounded


def test_without_a_listener_nothing_streams():
    """The terminal client and `stoic check` call counsel the old way, and must
    keep getting the old behaviour."""
    provider = StreamingProvider(GOOD)
    answer = engine_for(provider).counsel("someone insulted me and I am furious")
    assert not provider.streamed and provider.completed
    assert answer.grounded


def test_a_provider_that_cannot_stream_is_not_asked_to():
    class OldProvider:
        name = "anthropic"
        def complete(self, system, messages, *, effort="high"):
            return "The disturbance is the judgement you added [[discourses:1.25]]."

    seen = []
    answer = engine_for(OldProvider()).counsel(
        "someone insulted me and I am furious", on_paragraph=lambda t, c: seen.append(t)
    )
    assert seen == []
    assert answer.grounded


@pytest.mark.parametrize("chunk", [1, 2, 5, 17, 400])
def test_the_answer_does_not_depend_on_how_the_tokens_arrive(chunk):
    answer, seen = run(StreamingProvider(GOOD, chunk=chunk))
    assert answer.grounded
    assert len(seen) == 3
    assert "[1]" in answer.text and "[2]" in answer.text


# ------------------------------------------------------- through the server


def test_the_server_sends_each_paragraph_as_its_own_event(monkeypatch):
    """What the browser needs: paragraphs first, closing metadata last."""
    import json

    from fastapi.testclient import TestClient

    from stoic import server

    store = build_fixture_store()
    provider = StreamingProvider(GOOD)
    engine = StoicEngine(store, make_settings(), provider=provider)
    monkeypatch.setattr(server, "_store", store)
    monkeypatch.setattr(server, "_engine", engine)
    monkeypatch.setattr(server, "_settings", make_settings())
    monkeypatch.setattr(server, "_startup_error", None)

    response = TestClient(server.app).post(
        "/api/ask", json={"question": "someone insulted me and I am furious"}
    )
    events = [
        json.loads(chunk.strip()[5:])
        for chunk in response.text.split("\n\n")
        if chunk.strip().startswith("data:")
    ]
    kinds = [event["type"] for event in events]

    assert kinds.count("paragraph") == 3
    # Every paragraph is sent before the answer is declared finished.
    assert kinds.index("answered") > max(
        i for i, kind in enumerate(kinds) if kind == "paragraph"
    )
    assert kinds[-1] == "done"

    first = next(event for event in events if event["type"] == "paragraph")
    assert "[1]" in first["text"]
    assert first["citations"][0]["reference"]


def test_a_provider_that_cannot_stream_still_answers_the_old_way(monkeypatch):
    """The whole-answer event, unchanged, so nothing regresses for Anthropic."""
    import json

    from fastapi.testclient import TestClient

    from stoic import server

    class OldProvider:
        name = "anthropic"

        def complete(self, system, messages, *, effort="high"):
            return "The disturbance is the judgement you added [[discourses:1.25]]."

    store = build_fixture_store()
    engine = StoicEngine(store, make_settings(), provider=OldProvider())
    monkeypatch.setattr(server, "_store", store)
    monkeypatch.setattr(server, "_engine", engine)
    monkeypatch.setattr(server, "_settings", make_settings())
    monkeypatch.setattr(server, "_startup_error", None)

    response = TestClient(server.app).post(
        "/api/ask", json={"question": "someone insulted me and I am furious"}
    )
    kinds = [
        json.loads(chunk.strip()[5:])["type"]
        for chunk in response.text.split("\n\n")
        if chunk.strip().startswith("data:")
    ]
    assert "paragraph" not in kinds
    assert "voice" in kinds
