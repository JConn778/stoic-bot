import json

import pytest
from fastapi.testclient import TestClient

from stoic import server
from stoic.engine import StoicEngine
from tests.fixtures import build_fixture_store
from tests.test_engine import COUNCIL_SCRIPT, FakeClient, make_settings


@pytest.fixture
def client(monkeypatch):
    store = build_fixture_store()
    # Routed by speaker, so parallel council generation is deterministic.
    scripted = {**COUNCIL_SCRIPT, "default": "You handed them your will [[discourses:1.1/1]]."}
    settings = make_settings()
    engine = StoicEngine(store, settings, client=FakeClient(scripted))
    monkeypatch.setattr(server, "_store", store)
    monkeypatch.setattr(server, "_engine", engine)
    # Pin the settings the endpoint reports, so the test does not depend on
    # whatever provider the ambient environment happens to resolve to.
    monkeypatch.setattr(server, "_settings", settings)
    monkeypatch.setattr(server, "_startup_error", None)
    return TestClient(server.app)


def sse_events(response) -> list[dict]:
    events = []
    for chunk in response.text.split("\n\n"):
        chunk = chunk.strip()
        if chunk.startswith("data:"):
            events.append(json.loads(chunk[5:].strip()))
    return events


def test_corpus_endpoint_reports_translations_and_counts(client):
    body = client.get("/api/corpus").json()
    assert body["ready"] is True
    assert body["total"] == 7
    titles = {w["title"] for w in body["works"]}
    assert "Meditations" in titles
    discourses = next(w for w in body["works"] if w["id"] == "discourses")
    assert discourses["translator"] == "George Long"
    assert discourses["license"] == "Public domain"
    # The UI shows what is answering, so it has to be reported.
    assert body["model"] == "claude-opus-5"
    assert body["provider"] == "anthropic"
    assert body["backend"] == "claude-opus-5"


def test_context_endpoint_rejoins_a_chunked_section(client):
    # The id contains a slash; the route must not truncate it.
    body = client.get("/api/context/discourses:1.1/1").json()
    assert body["reference"] == "Discourses 1.1"
    assert body["author"] == "Epictetus"
    # Both parts of the chapter come back, so the quote can be read in place.
    assert "Concerning anger" in body["text"]
    assert "A second part" in body["text"]


def test_context_endpoint_404s_on_an_unknown_passage(client):
    assert client.get("/api/context/meditations:99.9").status_code == 404


def test_ask_counsel_streams_one_verified_voice(client):
    response = client.post(
        "/api/ask", json={"question": "someone insulted me and I am furious"}
    )
    assert response.status_code == 200
    events = sse_events(response)
    kinds = [e["type"] for e in events]
    assert "voice" in kinds and kinds[-1] == "done"

    voice = next(e for e in events if e["type"] == "voice")
    assert voice["grounded"] is True
    assert "[[" not in voice["text"]
    assert voice["citations"][0]["reference"].startswith("Discourses")


def test_ask_council_streams_each_voice_then_a_synthesis(client):
    response = client.post(
        "/api/ask",
        json={"question": "time is slipping away and I am angry", "mode": "council"},
    )
    events = sse_events(response)
    voices = [e for e in events if e["type"] == "voice"]
    # Seneca has no works in the corpus, so the room is two voices.
    assert len(voices) == 2
    assert {v["speaker"] for v in voices} == {"Epictetus", "Marcus Aurelius"}
    assert any(e["type"] == "synthesis" for e in events)
    assert events[-1]["type"] == "done"


def test_ask_rejects_an_unknown_mode(client):
    response = client.post(
        "/api/ask", json={"question": "hello", "mode": "seance"}
    )
    assert response.status_code == 422


def test_ask_reports_a_missing_corpus_instead_of_crashing(monkeypatch):
    monkeypatch.setattr(server, "_engine", None)
    monkeypatch.setattr(server, "_startup_error", "No corpus. Build it with: make corpus")
    response = TestClient(server.app).post("/api/ask", json={"question": "hello"})
    events = sse_events(response)
    assert events[0]["type"] == "error"
    assert "make corpus" in events[0]["message"]


def test_index_and_static_assets_are_served(client):
    assert client.get("/").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_corpus_endpoint_names_a_local_backend_by_host(monkeypatch):
    """Someone running a free local model should see which one is answering."""
    store = build_fixture_store()
    settings = make_settings(
        provider="local", model="llama3.1:8b", base_url="http://localhost:11434/v1"
    )
    monkeypatch.setattr(server, "_store", store)
    monkeypatch.setattr(server, "_settings", settings)
    monkeypatch.setattr(server, "_engine", StoicEngine(store, settings, client=FakeClient({})))
    monkeypatch.setattr(server, "_startup_error", None)

    body = TestClient(server.app).get("/api/corpus").json()
    assert body["provider"] == "local"
    assert body["backend"] == "llama3.1:8b · localhost:11434"


def test_a_closing_answer_is_reported_to_the_client(monkeypatch):
    """The UI disables the composer on this flag, so it has to reach the wire."""
    store = build_fixture_store()
    settings = make_settings()
    engine = StoicEngine(
        store,
        settings,
        client=FakeClient({"default": "Nothing further [[discourses:1.1/1]].\n\n[[END]]"}),
    )
    monkeypatch.setattr(server, "_store", store)
    monkeypatch.setattr(server, "_settings", settings)
    monkeypatch.setattr(server, "_engine", engine)
    monkeypatch.setattr(server, "_startup_error", None)

    response = TestClient(server.app).post(
        "/api/ask", json={"question": "someone insulted me and I am furious"}
    )
    voice = next(e for e in sse_events(response) if e["type"] == "voice")
    assert voice["closed"] is True
    assert "[[END]]" not in voice["text"]


def test_the_daily_challenge_endpoint_streams_a_grounded_challenge(monkeypatch):
    # Pin the day, or the theme — and so which citations are valid — shifts.

    from stoic import challenges

    monkeypatch.setattr(
        challenges, "for_date",
        lambda day=None: (challenges.FORMS[0], "attention", "time delay postpone present moment"),
    )
    store = build_fixture_store()
    settings = make_settings()
    engine = StoicEngine(
        store, settings,
        client=FakeClient({"default": "Account for your attention [[meditations:6.13]]. Name one."}),
    )
    monkeypatch.setattr(server, "_store", store)
    monkeypatch.setattr(server, "_settings", settings)
    monkeypatch.setattr(server, "_engine", engine)
    monkeypatch.setattr(server, "_startup_error", None)

    response = TestClient(server.app).get("/api/challenge")
    voice = next(e for e in sse_events(response) if e["type"] == "voice")
    assert voice["grounded"] is True
    assert voice["citations"], "a challenge must cite the passage it rests on"
    assert voice["form_id"] and voice["theme"], "the client needs these to judge the reply"
    assert voice["pressed"] is False


def test_the_reply_endpoint_reports_whether_it_pressed(monkeypatch):
    store = build_fixture_store()
    settings = make_settings()
    engine = StoicEngine(store, settings, client=FakeClient({"default": "unused"}))
    monkeypatch.setattr(server, "_store", store)
    monkeypatch.setattr(server, "_settings", settings)
    monkeypatch.setattr(server, "_engine", engine)
    monkeypatch.setattr(server, "_startup_error", None)

    response = TestClient(server.app).post(
        "/api/challenge/reply",
        json={"challenge": "Account for your attention.", "answer": "I don't know",
              "form_id": "inventory", "theme": "attention", "press_count": 0},
    )
    voice = next(e for e in sse_events(response) if e["type"] == "voice")
    assert voice["pressed"] is True
    assert voice["clarified"] is False
    assert voice["presses_left"] == 1


def test_a_question_about_the_challenge_is_flagged_as_such(monkeypatch):
    """The browser needs all three outcomes, not two.

    `pressed=False` alone used to mean "the challenge is over", so a question
    about what the challenge meant would have closed it — ending the exercise
    because someone wanted to understand it first.
    """
    store = build_fixture_store()
    settings = make_settings()
    engine = StoicEngine(
        store,
        settings,
        client=FakeClient(
            {"default": "I meant your actual day, not a hypothetical. "
                        "Which part of it did you choose?"}
        ),
    )
    monkeypatch.setattr(server, "_store", store)
    monkeypatch.setattr(server, "_settings", settings)
    monkeypatch.setattr(server, "_engine", engine)
    monkeypatch.setattr(server, "_startup_error", None)

    response = TestClient(server.app).post(
        "/api/challenge/reply",
        json={
            "challenge": "Account for your attention.",
            "answer": "When you say that, do you mean today or in general?",
            "form_id": "inventory",
            "theme": "attention",
            "press_count": 0,
        },
    )
    voice = next(e for e in sse_events(response) if e["type"] == "voice")
    assert voice["clarified"] is True
    assert voice["pressed"] is False
    # Asking costs nothing: both attempts survive.
    assert voice["presses_left"] == 2
