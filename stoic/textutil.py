"""Small text helpers shared by ingestion, retrieval and citation checking."""

from __future__ import annotations

import re
import unicodedata

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'-]*")

# Words that carry no retrieval signal against a philosophical corpus.
STOPWORDS = frozenset(
    """
    a about above after again against all am an and any are aren't as at be because been
    before being below between both but by can cannot could couldn't did didn't do does
    doesn't doing don't down during each few for from further had hadn't has hasn't have
    haven't having he her here hers herself him himself his how i i'd i'll i'm i've if in
    into is isn't it it's its itself let's me more most mustn't my myself no nor not of off
    on once only or other ought our ours ourselves out over own same shan't she should
    shouldn't so some such than that the their theirs them themselves then there these they
    this those through to too under until up very was wasn't we were weren't what when
    where which while who whom why with won't would wouldn't you your yours yourself
    yourselves just really things thing got get getting feel feeling lot want
    """.split()
)


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def normalize_for_match(text: str) -> str:
    """Aggressively normalise text so quotations can be compared to source.

    Collapses whitespace, unifies the several quote and dash characters that
    differ between editions, strips punctuation, and lowercases. Used to check
    that a quoted line really does appear in the passage it is attributed to.
    """
    text = unicodedata.normalize("NFKD", text)
    text = text.replace("’", "'").replace("‘", "'")
    text = text.replace("“", '"').replace("”", '"')
    text = re.sub(r"[‐-―]", "-", text)
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return normalize_whitespace(text)


def content_words(text: str, *, keep_stopwords: bool = False) -> list[str]:
    """Extract lowercase word tokens, dropping stopwords by default."""
    words = [w.lower() for w in _WORD_RE.findall(text)]
    if keep_stopwords:
        return words
    return [w for w in words if w not in STOPWORDS and len(w) > 2]


def truncate(text: str, limit: int) -> str:
    text = normalize_whitespace(text)
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "…"
