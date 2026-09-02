"""Shared test setup.

The suite must not read the developer's own `.env`. Without this, `make test`
passes in CI — which has no `.env` — and fails on the machine of anyone who has
actually configured the app, which is precisely backwards. Worse, the failures
appear immediately after a successful setup, so they read as "the setup broke
the tests" when nothing is wrong at all.
"""

import pytest
from fastapi.testclient import TestClient

from stoic import config, server
from stoic.engine import StoicEngine
from tests.fixtures import build_fixture_store
from tests.test_engine import COUNCIL_SCRIPT, FakeClient, make_settings


@pytest.fixture(autouse=True)
def _no_developer_dotenv(monkeypatch):
    """Stop `load_settings()` reading .env from the repository root.

    Autouse rather than opt-in: a test that silently depends on a personal
    config file is a trap for whoever runs it next, and there is no test here
    that legitimately wants one.
    """
    monkeypatch.setattr(config, "_load_dotenv", lambda: None)


@pytest.fixture
def client(monkeypatch):
    """The web app, wired to the fixture corpus and a scripted model.

    Here rather than in one test module because more than one of them needs it,
    and importing a fixture across test files works but reads as an unused
    import to every linter that looks at it.
    """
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
    # No microphone unless a test asks for one.
    monkeypatch.setattr(server, "_transcriber", None)
    return TestClient(server.app)
