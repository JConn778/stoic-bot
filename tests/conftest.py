"""Shared test setup.

The suite must not read the developer's own `.env`. Without this, `make test`
passes in CI — which has no `.env` — and fails on the machine of anyone who has
actually configured the app, which is precisely backwards. Worse, the failures
appear immediately after a successful setup, so they read as "the setup broke
the tests" when nothing is wrong at all.
"""

import pytest

from stoic import config


@pytest.fixture(autouse=True)
def _no_developer_dotenv(monkeypatch):
    """Stop `load_settings()` reading .env from the repository root.

    Autouse rather than opt-in: a test that silently depends on a personal
    config file is a trap for whoever runs it next, and there is no test here
    that legitimately wants one.
    """
    monkeypatch.setattr(config, "_load_dotenv", lambda: None)
