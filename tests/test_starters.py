"""The rail offers the same openings everywhere, and the texts can meet them."""

from __future__ import annotations

import json
import re

import pytest

from stoic import config
from stoic.starters import STARTERS

WEB_APP = config.REPO_ROOT / "web" / "app.js"
ARTIFACT = config.REPO_ROOT / "artifact" / "page.html"


def _js_starters() -> list[str]:
    """The list as the served app actually has it, parsed from the source."""
    source = WEB_APP.read_text(encoding="utf-8")
    match = re.search(r"const STARTERS = (\[.*?\]);", source, re.DOTALL)
    assert match, "web/app.js no longer declares a STARTERS array"
    # Trailing commas are fine in JavaScript and not in JSON.
    return json.loads(re.sub(r",(\s*\])", r"\1", match.group(1)))


def test_the_served_app_offers_exactly_what_python_defines():
    """Two copies of a list is two lists, and they drift.

    The served app cannot fetch these - the rail renders before any request,
    and /api/corpus returns an error rather than a payload when the corpus is
    missing - so the copy in app.js is real and this is what keeps it honest.
    """
    assert _js_starters() == STARTERS


def test_the_phone_build_takes_them_from_the_generated_data():
    """The hosted page is a port, and a retyped list is how a port drifts."""
    source = ARTIFACT.read_text(encoding="utf-8")
    assert "const STARTERS = D.starters;" in source


def test_nothing_shuffles_them():
    """They are meant to become familiar. Rotation is the opposite of that."""
    for path in (WEB_APP, ARTIFACT, config.REPO_ROOT / "web" / "index.html"):
        text = path.read_text(encoding="utf-8").lower()
        assert "shuffle" not in text, f"{path.name} still rotates the rail"


def test_they_name_a_state_rather_than_a_situation():
    """A short opening is one you can see yourself in; a long one is a story.

    The set this replaced ran to "My co-founder took credit for my work in
    front of the board" - useful to whoever was living that week, and nobody
    else. Length is a crude proxy for that, but it is the one that catches a
    scenario being smuggled back in.
    """
    for opening in STARTERS:
        assert len(opening) <= 46, opening
    assert len(set(STARTERS)) == len(STARTERS), "an opening is listed twice"


@pytest.mark.skipif(
    not config.load_settings().corpus_path.exists(),
    reason="needs a built corpus (make setup)",
)
def test_the_corpus_can_actually_meet_every_opening():
    """An opening the texts cannot answer is a withheld answer as a welcome.

    This is why the wording was chosen against real retrieval rather than for
    how it reads: `is_thin` is the same signal the engine uses to tell the
    model it is working from scraps.
    """
    from stoic.corpus import CorpusStore
    from stoic.retrieval import retrieve

    settings = config.load_settings()
    store = CorpusStore.open(settings.corpus_path)
    for opening in STARTERS:
        found = retrieve(store, opening, limit=settings.passages_per_query)
        assert not found.is_thin(settings.relevance_floor), opening
