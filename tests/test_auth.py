"""STOIC_PASSWORD: the one thing standing between this app and anyone who can
reach it, once it is reachable by more than the person at the keyboard - a
phone on the same network, or a host on the open internet. Unset, nothing
here changes: that is the trust model the rest of the app has always assumed.
"""

from __future__ import annotations

import base64

from fastapi.testclient import TestClient

from stoic import server
from stoic.engine import StoicEngine
from tests.fixtures import build_fixture_store
from tests.test_engine import FakeClient, make_settings


def _client(monkeypatch, *, password):
    store = build_fixture_store()
    settings = make_settings(password=password)
    engine = StoicEngine(store, settings, client=FakeClient(["An answer [[discourses:1.1/1]]."]))
    monkeypatch.setattr(server, "_store", store)
    monkeypatch.setattr(server, "_engine", engine)
    monkeypatch.setattr(server, "_settings", settings)
    monkeypatch.setattr(server, "_startup_error", None)
    monkeypatch.setattr(server, "_transcriber", None)
    return TestClient(server.app)


def _basic(password: str) -> dict:
    token = base64.b64encode(f"anything:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def test_no_password_set_needs_no_credentials(monkeypatch):
    """Unset is the historical default and must stay exactly as open as it
    always was - one person, trusted because only they could reach it."""
    client = _client(monkeypatch, password=None)
    assert client.get("/api/corpus").status_code == 200
    assert client.get("/").status_code == 200


def test_a_password_blocks_a_request_with_no_credentials(monkeypatch):
    client = _client(monkeypatch, password="letmein")
    response = client.get("/api/corpus")
    assert response.status_code == 401
    assert "Basic" in response.headers["www-authenticate"]


def test_a_password_blocks_the_wrong_credentials(monkeypatch):
    client = _client(monkeypatch, password="letmein")
    response = client.get("/api/corpus", headers=_basic("not-it"))
    assert response.status_code == 401


def test_the_right_password_gets_through(monkeypatch):
    """The username is never checked - only the password - so any username
    the browser's own prompt happens to store alongside it still works."""
    client = _client(monkeypatch, password="letmein")
    response = client.get("/api/corpus", headers=_basic("letmein"))
    assert response.status_code == 200


def test_the_gate_covers_the_page_itself_not_only_the_api(monkeypatch):
    """A password that only protected /api/* and left the page and its
    static assets open would not actually be a gate."""
    client = _client(monkeypatch, password="letmein")
    assert client.get("/").status_code == 401
    assert client.get("/static/app.js").status_code == 401
    assert client.get("/", headers=_basic("letmein")).status_code == 200
