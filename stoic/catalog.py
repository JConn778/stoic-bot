"""The canonical catalogue of authors and works in the corpus.

This module is reference data, not logic. It fixes three things that everything
else depends on:

* which philosophers exist and which works are genuinely theirs,
* how a passage in each work is cited (the canonical locus format), and
* where the public-domain source text is fetched from.

Only works with surviving primary text and a public-domain English translation
are listed. Doxographical reports *about* the early Stoa (Zeno, Cleanthes,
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
        translator="George Long",
        translation_year=1862,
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
    "enchiridion": Work(
        id="enchiridion",
        author_id="epictetus",
        title="The Encheiridion, or Manual",
        cite_title="Enchiridion",
        translator="George Long",
        translation_year=1877,
        license="Public domain",
        wikisource_root="The Discourses of Epictetus; with the Encheiridion and Fragments",
        subpage_pattern=r"^The Encheiridion,? or Manual$",
        expected_divisions=1,
        expected_min_passages=40,
        notes="Cited by chapter, e.g. Enchiridion 5.",
    ),
    "letters": Work(
        id="letters",
        author_id="seneca",
        title="Moral Letters to Lucilius",
        cite_title="Letters",
        translator="Richard Mott Gummere",
        translation_year=1917,
        license="Public domain",
        wikisource_root="Moral letters to Lucilius",
        subpage_pattern=r"^Letter\s+(\d+)$",
        expected_divisions=124,
        expected_min_passages=124,
        notes="Cited by letter number, e.g. Letters 78.",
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


ROMAN = {
    "I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6,
    "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12,
}


def to_int(token: str) -> int | None:
    """Parse an arabic or roman division number as found in source headings."""
    token = token.strip()
    if token.isdigit():
        return int(token)
    return ROMAN.get(token.upper())
