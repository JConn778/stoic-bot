"""Deciding when a piece of a half-written answer is whole enough to check.

The point of this file is a scheduling problem, not a text problem. An answer
cannot be shown before it has been verified, and verification needs complete
units; but waiting for the *whole* answer means ten or fifteen seconds of
silence on a local model, which is the difference between a conversation and a
walkie-talkie.

The way out is that `citations.validate` is already paragraph-local. Every check
it makes - a marker naming a passage that was not retrieved, a quotation that is
not verbatim, a doctrinal claim with no citation - resolves against the passages
retrieved before generation started. None of them needs to see the rest of the
answer. So a paragraph can be checked the moment it is complete, and shown the
moment it passes, and the guarantee is exactly the one the whole-answer pass
gives.

Two things make "the moment it is complete" harder than splitting on a blank
line, and both are the reason this is a class rather than a function.

**Reasoning models think out loud.** `<think>` blocks arrive inline and must
never reach the reader. A block that is still open has no closing tag yet, so
the safe reading of the text so far is `strip_reasoning` applied to everything
received - which shortens as a block opens and lengthens again when it closes.

**Quotations can straddle a blank line.** `QUOTE_RE` matches an opening quote
through to a closing one, newlines included, so a quotation begun in one
paragraph and finished in the next appears unclosed in both - and an unclosed
quotation is not a quotation, so neither half would be checked at all. That is
a hole in the guarantee rather than a cosmetic problem, so a paragraph with an
odd number of quote marks is held back and joined to the one that follows.
"""

from __future__ import annotations

from stoic.providers.openai_compatible import THINK_BLOCK, UNCLOSED_THINK

# Every character a model might use to open or close a quotation. Counting them
# is crude and deliberately so: the question is only "might a quotation still be
# open here", and holding a paragraph back costs a moment.
QUOTE_MARKS = '"“”„«»'


def quotes_balanced(text: str) -> bool:
    return sum(text.count(mark) for mark in QUOTE_MARKS) % 2 == 0


class ParagraphStream:
    """Feed it deltas; it gives back paragraphs that are ready to verify."""

    def __init__(self):
        self._raw = ""
        self._released = 0   # characters of clean text already handed over

    def feed(self, delta: str) -> list[str]:
        self._raw += delta
        return self._drain(final=False)

    def finish(self) -> list[str]:
        """Whatever is left. The last paragraph has no blank line after it."""
        return self._drain(final=True)

    def _clean(self) -> str:
        """Everything received so far, with any thinking taken out.

        Not stripped, unlike `strip_reasoning`: the trailing blank line is the
        signal that a paragraph is finished, and stripping it means the last
        completed paragraph is never released until the stream ends. That was
        the first bug this file had.
        """
        return UNCLOSED_THINK.sub("", THINK_BLOCK.sub("", self._raw))

    @property
    def text(self) -> str:
        """The answer as it stands, tidied - for recording and for repair."""
        return self._clean().strip()

    def _drain(self, *, final: bool) -> list[str]:
        clean = self._clean()
        pending = clean[self._released:]
        ready: list[str] = []
        held = ""

        while True:
            split = pending.find("\n\n")
            if split == -1:
                break
            candidate = (held + pending[:split]).strip()
            consumed = split + 2
            if candidate and not quotes_balanced(candidate):
                # A quotation is still open. Keep it and take the next
                # paragraph too, so the pair can be checked together.
                held = held + pending[:consumed]
                pending = pending[consumed:]
                self._released += consumed
                continue
            if candidate:
                ready.append(candidate)
            held = ""
            pending = pending[consumed:]
            self._released += consumed

        if final:
            last = (held + pending).strip()
            if last:
                ready.append(last)
            self._released = len(clean)
        elif held:
            # Give back the characters belonging to the held paragraph, so the
            # next feed sees it again rather than losing it.
            self._released -= len(held)

        return ready
