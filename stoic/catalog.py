"""The canonical catalogue of authors and works in the corpus.

This module is reference data, not logic. It fixes three things that everything
else depends on:

* which philosophers exist and which works are genuinely theirs,
* how a passage in each work is cited (the canonical locus format), and
* where the public-domain source text is fetched from.

Only works with surviving primary text, a public-domain English translation,
and an edition that carries its own canonical numbering are listed. The last
condition is not pedantry: the Standard Ebooks Meditations has George Long's
text but no section numbers, and numbering it by paragraph position puts
4.7 at 4.8 — every citation in the work quietly wrong.

Epictetus' Enchiridion and Seneca's Moral Letters are absent for want of a
verified source, not because they do not belong. Seneca therefore has no works
here and cannot speak until one is found. Doxographical reports *about* the early Stoa (Zeno, Cleanthes,
Chrysippus) are deliberately absent: what survives of them is secondhand
summary, and this project does not put words in a philosopher's mouth.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Author:
    id: str
    name: str
    dates: str
    # A one-line, factual orientation used in the UI, not in generated prose.
    note: str


@dataclass(frozen=True)
class Work:
    id: str
    author_id: str
    title: str
    # Short form used when rendering a citation, e.g. "Meditations 4.7".
    cite_title: str
    translator: str
    translation_year: int
    license: str
    # Root page title on en.wikisource.org; subpages are discovered from it.
    wikisource_root: str
    # Regex matched against the subpage remainder to select real content pages
    # and capture the canonical division number.
    subpage_pattern: str
    # Structural expectations used by `stoic.ingest verify` as a tripwire.
    # A mismatch is reported loudly; the built corpus is always the source of
    # truth, these numbers only catch a silently broken parse.
    expected_divisions: int | None = None
    expected_min_passages: int = 0
    # Shape a canonical locus must take, checked by `stoic.ingest verify`.
    # A locus that does not match means the parser produced a reference that
    # would not resolve against the printed edition.
    locus_pattern: str = r"^\d+$"
    notes: str = ""


AUTHORS: dict[str, Author] = {
    "marcus_aurelius": Author(
        id="marcus_aurelius",
        name="Marcus Aurelius",
        dates="121-180 CE",
        note=(
            "Roman emperor. The Meditations are his private notebooks, written "
            "to himself and never intended for publication."
        ),
    ),
    "epictetus": Author(
        id="epictetus",
        name="Epictetus",
        dates="c. 50-135 CE",
        note=(
            "Born enslaved, later freed, and taught in Nicopolis. He wrote "
            "nothing himself; the Discourses and Enchiridion are his student "
            "Arrian's records of his teaching."
        ),
    ),
    "seneca": Author(
        id="seneca",
        name="Seneca the Younger",
        dates="c. 4 BCE - 65 CE",
        note=(
            "Roman statesman, playwright and advisor to Nero. The Moral Letters "
            "to Lucilius are the largest body of Stoic practical advice to "
            "survive from antiquity."
        ),
    ),
}


WORKS: dict[str, Work] = {
    "meditations": Work(
        id="meditations",
        author_id="marcus_aurelius",
        title="Meditations",
        cite_title="Meditations",
        translator="Meric Casaubon",
        translation_year=1634,
        license="Public domain",
        wikisource_root="The Thoughts of the Emperor Marcus Aurelius Antoninus",
        subpage_pattern=r"^Book\s+([IVXL]+|\d+)$",
        expected_divisions=12,
        expected_min_passages=400,
        locus_pattern=r"^\d+\.\d+$",
        notes="Cited as book.section, e.g. Meditations 4.7.",
    ),
    "discourses": Work(
        id="discourses",
        author_id="epictetus",
        title="The Discourses of Epictetus",
        cite_title="Discourses",
        translator="George Long",
        translation_year=1877,
        license="Public domain",
        wikisource_root="The Discourses of Epictetus; with the Encheiridion and Fragments",
        subpage_pattern=r"^Book\s+([IVXL]+|\d+)$",
        expected_divisions=4,
        expected_min_passages=90,
        locus_pattern=r"^\d+\.\d+$",
        notes="Cited as book.chapter, e.g. Discourses 1.1.",
    ),
}


# Which works each philosopher is permitted to speak from in council mode.
# A persona may never cite outside this set.
AUTHOR_WORKS: dict[str, list[str]] = {
    author_id: [w.id for w in WORKS.values() if w.author_id == author_id]
    for author_id in AUTHORS
}


def work(work_id: str) -> Work:
    try:
        return WORKS[work_id]
    except KeyError:  # pragma: no cover - guarded by callers
        raise KeyError(f"unknown work: {work_id!r}") from None


def author(author_id: str) -> Author:
    try:
        return AUTHORS[author_id]
    except KeyError:  # pragma: no cover - guarded by callers
        raise KeyError(f"unknown author: {author_id!r}") from None


def format_reference(work_id: str, locus: str) -> str:
    """Render a human-readable citation label, e.g. ('meditations', '4.7') -> 'Meditations 4.7'."""
    return f"{work(work_id).cite_title} {locus}"


_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def to_int(token: str) -> int | None:
    """Parse an arabic or roman division number as found in source headings.

    Meditations sections run past XL and Discourses chapters past XXX, so this
    parses roman numerals properly rather than from a small lookup table.
    """
    token = token.strip().upper().rstrip(".")
    if not token:
        return None
    if token.isdigit():
        return int(token)
    if any(c not in _ROMAN_VALUES for c in token):
        return None
    total = 0
    for i, c in enumerate(token):
        value = _ROMAN_VALUES[c]
        nxt = _ROMAN_VALUES.get(token[i + 1]) if i + 1 < len(token) else 0
        total += -value if nxt > value else value
    return total or None
