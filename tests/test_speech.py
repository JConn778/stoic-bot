"""Speaking answers aloud, and the two things that must not slip.

The browser is where this feature really lives, so these are the invariants
that can be checked without one: that no answer can reach the screen without
also reaching the speech queue, and that nothing is ever spoken by a voice
that is not on this machine.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import textwrap

import pytest

from stoic import config

WEB_APP = config.REPO_ROOT / "web" / "app.js"


def _source() -> str:
    return WEB_APP.read_text(encoding="utf-8")


def _pure_functions() -> str:
    """`spokenText` and `speechChunks` verbatim, to run under node.

    They touch no DOM, which is deliberate: it is what lets the part that has
    to be exactly right be tested rather than eyeballed.
    """
    source = _source()
    chunk = re.search(r"^const SPEECH_CHUNK = \d+;$", source, re.MULTILINE)
    assert chunk, "web/app.js no longer declares SPEECH_CHUNK"
    start = source.index("function spokenText(")
    end = source.index("function refreshVoices(")
    return chunk.group(0) + "\n" + source[start:end]


requires_node = pytest.mark.skipif(
    shutil.which("node") is None, reason="needs node to run the browser functions"
)


def _run_js(body: str) -> str:
    script = _pure_functions() + "\n" + textwrap.dedent(body)
    done = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, timeout=30
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@requires_node
def test_a_citation_number_is_never_spoken():
    """The whole design rests on this: footnotes are not read aloud.

    And not merely deleted - "as he wrote [1]." must not be read as
    "as he wrote ."
    """
    out = _run_js("""
        const cases = [
          "He wrote [1]. And also [2] here.",
          "[1] Leading marker.",
          "Two together [1][2] mid-sentence.",
          "Nothing to strip at all.",
        ];
        console.log(JSON.stringify(cases.map(spokenText)));
    """)
    spoken = json.loads(out)
    assert spoken == [
        "He wrote. And also here.",
        "Leading marker.",
        "Two together mid-sentence.",
        "Nothing to strip at all.",
    ]
    assert not any(re.search(r"\[\d+\]", s) for s in spoken)
    assert not any(" ." in s or " ," in s for s in spoken)


@requires_node
def test_a_long_answer_is_broken_into_speakable_pieces():
    """Chrome stops speaking somewhere past a quarter minute, so long answers
    are sent as a run of short utterances rather than one long one."""
    out = _run_js("""
        const text = "First short one.\\n\\n" + "A sentence of some length. ".repeat(40);
        const pieces = speechChunks(text);
        console.log(JSON.stringify({
          n: pieces.length,
          longest: Math.max(...pieces.map((p) => p.length)),
          rejoined: pieces.join(" ").includes("A sentence of some length."),
        }));
    """)
    result = json.loads(out)
    assert result["n"] > 1
    assert result["longest"] <= 240
    assert result["rejoined"]


def test_every_answer_on_screen_is_also_offered_to_speech():
    """`say` is called inside `addAnswer`, not at its call sites.

    There are five places an answer is rendered - counsel, each voice of the
    room, the synthesis, the challenge and its replies. Speaking at each of
    them is an invitation to add a sixth and forget.
    """
    source = _source()
    body = source[source.index("function addAnswer("):source.index("function addError(")]
    assert "say(payload);" in body


def test_nothing_is_spoken_by_a_voice_that_is_not_on_this_machine():
    """Some browsers list network voices beside the local ones. Choosing one
    would send the answer away to be read, which is the thing this app does
    not do."""
    source = _source()
    body = source[source.index("function refreshVoices("):source.index("function updateSpeechToggle(")]
    assert "voice.localService" in body
    # And with no local voice, the feature is withdrawn rather than downgraded.
    toggle = source[source.index("function updateSpeechToggle("):source.index("function say(")]
    assert "localVoices.length > 0" in toggle
