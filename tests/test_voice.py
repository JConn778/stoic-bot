"""Reported from real use: a reply to the day's challenge talked *about* the
person, in the third person, as though summarising the exchange for someone
else in the room - "they said..." rather than "you said...". Two things fed
that: MODERN_VOICE (shared by every generating prompt) never actually told
the model to address the person as "you", and the challenge-reply/clarify
data blocks were themselves written in the third person ("Their answer:",
"What they asked about it:") right before the model had to speak.
"""

from __future__ import annotations

from stoic import prompts


def test_modern_voice_requires_direct_address():
    assert '"you"' in prompts.MODERN_VOICE
    assert "not about them" in prompts.MODERN_VOICE


def test_modern_voice_is_shared_by_every_generating_prompt():
    """The rule has to reach every place a reply is actually written, not just
    counsel - it was the challenge-reply path that surfaced the bug."""
    assert prompts.MODERN_VOICE in prompts.COUNSEL_SYSTEM
    assert prompts.MODERN_VOICE in prompts.CHALLENGE_SYSTEM
    assert prompts.MODERN_VOICE in prompts.CHALLENGE_REPLY_SYSTEM
    assert prompts.MODERN_VOICE in prompts.CHALLENGE_CLARIFY_SYSTEM


def test_the_reply_prompt_does_not_prime_third_person():
    """The data block handed to the model must not itself say "their answer" -
    that framing bled into replies that talked about the person rather than
    to them."""
    built = prompts.challenge_reply_prompt("challenge", "answer", 0, 2, "good")
    assert "their answer" not in built.lower()
    assert "answer you were given" in built.lower()


def test_the_clarify_prompt_does_not_prime_third_person():
    built = prompts.challenge_clarify_prompt("challenge", "question")
    assert "what they asked" not in built.lower()
    assert "question you were asked" in built.lower()
