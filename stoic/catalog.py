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
source whose numbering can be verified, not because they do not belong. Seneca
speaks through the Dialogues instead, which Standard Ebooks carries in Aubrey
Stewart's translation with every chapter numbered in the markup itself.

Doxographical reports *about* the early Stoa (Zeno, Cleanthes, Chrysippus) are
deliberately absent: what survives of them is secondhand summary, and this
project does not put words in a philosopher's mouth.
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
    # The most parts one locus may hold before it looks like several divisions
    # run together. Set just above what the edition legitimately contains, so
    # it catches a parse regression rather than a wordy philosopher: Discourses
    # 4.1, "On freedom", really does run to forty-seven.
    max_parts_per_locus: int = 12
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
            "Roman statesman, playwright and advisor to Nero. His dialogues are "
            "written to named people about particular troubles - a friend's "
            "anger, a mother's grief, a life spent on the wrong things."
        ),
    ),
}


# Seneca's dialogues, each its own work because that is how each is cited: "On
# Anger 2.14", not "Dialogues, on anger, 2.14". The three with books are cited
# book.chapter; the rest by chapter alone.
#
#   (work id, title, books, chapters)
SENECA_DIALOGUES: list[tuple[str, str, int, int]] = [
    ("seneca_anger", "On Anger", 3, 100),
    ("seneca_benefits", "On Benefits", 7, 228),
    ("seneca_clemency", "On Clemency", 2, 33),
    ("seneca_happy_life", "On a Happy Life", 1, 28),
    ("seneca_leisure", "On Leisure", 1, 8),
    ("seneca_peace_of_mind", "On Peace of Mind", 1, 17),
    ("seneca_providence", "On Providence", 1, 6),
    ("seneca_firmness", "On the Firmness of the Wise Person", 1, 19),
    ("seneca_shortness_of_life", "On the Shortness of Life", 1, 20),
    ("seneca_helvia", "To Helvia, on Consolation", 1, 20),
    ("seneca_marcia", "To Marcia, on Consolation", 1, 26),
    ("seneca_polybius", "To Polybius, on Consolation", 1, 18),
]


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
        max_parts_per_locus=20,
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
        max_parts_per_locus=50,
        notes="Cited as book.chapter, e.g. Discourses 1.1.",
    ),
    **{
        work_id: Work(
            id=work_id,
            author_id="seneca",
            title=title,
            cite_title=title,
            translator="Aubrey Stewart",
            translation_year=1889,
            license="Public domain",
            # Sourced from the Standard Ebooks edition rather than Wikisource
            # directly; the root is recorded for provenance.
            wikisource_root=f"{title} (Stewart)",
            subpage_pattern=r"^$",
            # The top-level numbering: books where a work has them, chapters
            # where it does not. On a Happy Life is cited "On a Happy Life 12",
            # so its divisions are its twenty-eight chapters.
            expected_divisions=books if books > 1 else chapters,
            expected_min_passages=max(1, int(chapters * 0.9)),
            locus_pattern=r"^\d+\.\d+$" if books > 1 else r"^\d+$",
            notes=(
                f"Cited as book.chapter, e.g. {title} 2.1."
                if books > 1
                else f"Cited by chapter, e.g. {title} 3."
            ),
        )
        for work_id, title, books, chapters in SENECA_DIALOGUES
    },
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
