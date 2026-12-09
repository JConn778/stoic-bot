"""The showcase build re-checks every saved example with the app's verifier.

These use synthetic passages, like the rest of the suite: they test that the
build gate holds, not what any Stoic wrote.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("lantern_build", ROOT / "lantern" / "build.py")
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)

PASSAGE = (
    "FIXTURE TEXT. Remove the judgment and the sense of injury goes with it; "
    "remove the sense of injury and the harm itself is gone."
)


def _reply(text: str, passage: str = PASSAGE) -> dict:
    return {
        "speaker": "Stoic counsel",
        "speaker_id": "counsel",
        "grounded": True,
        "closed": False,
        "text": text,
        "citations": [
            {
                "n": 1,
                "id": "meditations:4.7",
                "work_id": "meditations",
                "author_id": "marcus_aurelius",
                "locus": "4.7",
                "text": passage,
                "source_url": "https://example.invalid/4.7",
            }
        ],
    }


GOOD = 'Marcus tells himself to "remove the judgment and the sense of injury goes with it" [1].'


def test_a_verbatim_quotation_passes():
    allowed = build.verify_reply(_reply(GOOD), "t", corpus=None)
    assert list(allowed) == ["meditations:4.7"]


def test_an_altered_quotation_fails_the_build():
    bad = GOOD.replace("judgment", "opinion")
    with pytest.raises(build.BuildError, match="no longer verifies"):
        build.verify_reply(_reply(bad), "t", corpus=None)


def test_corpus_drift_under_a_citation_fails_the_build():
    with pytest.raises(build.BuildError, match="has changed"):
        build.verify_reply(_reply(GOOD), "t", corpus={"meditations:4.7": PASSAGE + " More."})


def test_a_marker_without_a_citation_fails():
    with pytest.raises(build.BuildError, match="do not match"):
        build.verify_reply(_reply(GOOD + " Also this [2]."), "t", corpus=None)


def test_a_withheld_reply_is_never_an_example():
    reply = _reply(GOOD)
    reply["grounded"] = False
    with pytest.raises(build.BuildError, match="withheld"):
        build.verify_reply(reply, "t", corpus=None)


def test_quoted_words_are_located_for_highlighting():
    spans = build.quote_spans(PASSAGE, ["remove the judgment and the sense of injury goes with it"])
    assert len(spans) == 1
    s, e = spans[0]
    assert PASSAGE[s:e] == "Remove the judgment and the sense of injury goes with it"


def test_build_script_needs_only_the_standard_library(tmp_path):
    """build.py imports nothing outside the stdlib and the stoic package."""
    code = (
        "import sys; sys.path.insert(0, '.');"
        "import importlib.util as u;"
        "s = u.spec_from_file_location('b', 'lantern/build.py');"
        "m = u.module_from_spec(s); s.loader.exec_module(m);"
        "import json; print(json.dumps(sorted(k for k in sys.modules if k.split('.')[0] in "
        "{'fastapi','uvicorn','anthropic','pydantic','starlette'})))"
    )
    out = subprocess.run(
        [sys.executable, "-S", "-c", code], cwd=ROOT, capture_output=True, text=True, check=True
    )
    assert json.loads(out.stdout) == []
