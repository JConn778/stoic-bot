"""An offline fixture corpus.

The text here is deliberately synthetic — invented sentences that merely carry
the right vocabulary — so that no test can be mistaken for a claim about what a
Stoic actually wrote. Tests exercise mechanism; the real text arrives only
through `make setup`.

It mirrors the shape of the built corpus: every catalogued work is present,
three authors speak, and one locus is split across parts.

The handful of passages below are written out because tests reach for them by
reference. The rest are generated from the catalogue, one per work, so that
adding a work does not quietly leave a hole here - `stoic.ingest verify` reports
a work with no passages as "not ingested at all", which is exactly what it
should say, and a fixture that triggers it is a fixture that has fallen behind.
"""

from __future__ import annotations

from stoic.corpus import CorpusStore
from stoic.corpus.models import Passage, make_passage_id

FIXTURE_PASSAGES = [
    (
        "meditations", "marcus_aurelius", "4.7", 0,
        "FIXTURE TEXT. Remove the judgment and the sense of injury goes with it; "
        "remove the sense of injury and the harm itself is gone.",
    ),
    (
        "meditations", "marcus_aurelius", "2.1", 0,
        "FIXTURE TEXT. Say to yourself at dawn that you will meet with people who "
        "are meddling and ungrateful, and that their fault cannot touch your own work.",
    ),
    (
        "meditations", "marcus_aurelius", "6.13", 0,
        "FIXTURE TEXT. On time and the shortness of life, and how a person hastens "
        "past the present moment while planning for a future never held.",
    ),
    (
        "discourses", "epictetus", "1.1", 1,
        "FIXTURE TEXT. Concerning anger and insult, and how the one who reviles you "
        "has no power over your will unless you hand it to them.",
    ),
    (
        "discourses", "epictetus", "1.1", 2,
        "FIXTURE TEXT. A second part of the same chapter, continuing on the subject "
        "of what is up to us and what belongs to fortune.",
    ),
    (
        "discourses", "epictetus", "1.25", 0,
        "FIXTURE TEXT. People are disturbed not by events but by their opinions "
        "about events; the disturbance is added by the person, not by the thing.",
    ),
    (
        "discourses", "epictetus", "2.5", 0,
        "FIXTURE TEXT. On wealth and poverty and pain, and on bearing what cannot "
        "be avoided without adding grief to it.",
    ),
]


def _generated() -> list[tuple[str, str, str, int, str]]:
    """One passage for every work the written-out ones do not cover."""
    from stoic import catalog

    covered = {work_id for work_id, *_ in FIXTURE_PASSAGES}
    rows = []
    for work in catalog.WORKS.values():
        if work.id in covered:
            continue
        # A locus of the shape this work's citations must take, so the
        # reference-format check has something real to look at.
        locus = "1.1" if "\\." in work.locus_pattern else "1"
        rows.append((
            work.id, work.author_id, locus, 0,
            f"FIXTURE TEXT. A stand-in passage for {work.title}, carrying no "
            "claim about what anyone wrote, so that every catalogued work is "
            "represented here as it is in a built corpus.",
        ))
    return rows


ALL_FIXTURE_PASSAGES = FIXTURE_PASSAGES + _generated()


def build_fixture_store() -> CorpusStore:
    store = CorpusStore.in_memory()
    passages = [
        Passage(
            id=make_passage_id(work_id, locus, part),
            work_id=work_id,
            author_id=author_id,
            locus=locus,
            part=part,
            text=text,
            source_url=f"https://en.wikisource.org/wiki/FIXTURE/{work_id}/{locus}",
        )
        for work_id, author_id, locus, part, text in ALL_FIXTURE_PASSAGES
    ]
    store.add_passages(passages)
    store.finalize()
    return store
