"""A plain-English restatement of one passage, for reading past the period English.

Casaubon (1634), Long (1877) and Stewart (1889) wrote for readers of their own
century. That is exactly why their translations carry the numbering this
project depends on - a modern edition rarely does - but it means "thou",
inverted clauses and words like "entelechy" stand between a reader and a
passage they have already opened, verified marker and all.

The one honest thing to say about this feature: there is no way to mechanically
verify that a paraphrase is *faithful* the way a quotation can be verified
against source text. Faithfulness of a rewording is a judgement call, not a
string match, so - unlike everything else in this project - this is not put
behind the citation guarantee. It is labelled in the interface as a reading
aid, not a citation, for exactly that reason.

What CAN be checked mechanically is drift in the other direction: from
restating what a passage says into interpreting what it means for the reader -
advice, a modern example, "the lesson here is". That is deliberately left to
the reader (their words, on this: "it should be up to the user to interpret
what is meant by the words shared by the stoics"), and a gloss that oversteps
into doing their interpreting for them is worse than no gloss at all.
`is_interpretive` is that check.
"""

from __future__ import annotations

import re

# Deliberately narrow, in the style of challenges.is_non_answer and
# citations.makes_doctrinal_claim: false negatives are fine here (a faithful
# restatement is still let through even if some interpretive language slips by
# undetected), false positives are not (rejecting a good, plain restatement
# because it happened to use "you" the way the passage itself does).
#
# Ordinary restatement of a passage addressed to "you" - which many of these
# passages are, in the original - is not flagged by any of these; only the
# specific framing of teaching a lesson TO A MODERN READER is.
_INTERPRETIVE = (
    r"\bnext time\b",
    r"\bthis (?:means|teaches|shows) (?:that )?you\b",
    r"\bthe lesson (?:here|is)\b",
    r"\bapply this\b",
    r"\byou should\b",
    r"\byou (?:can|could|might) use this\b",
    r"\bin (?:today's|modern|our) (?:world|society|life)\b",
    r"\bfor example,? (?:if|when|imagine|say)\b",
    r"\bin your (?:own )?life\b",
    r"\bthink of (?:it like|a time)\b",
)
_INTERPRETIVE_RE = re.compile("|".join(_INTERPRETIVE), re.IGNORECASE)


def is_interpretive(text: str) -> bool:
    """True when a gloss has drifted from restating a passage into advising."""
    return bool(_INTERPRETIVE_RE.search(text))
