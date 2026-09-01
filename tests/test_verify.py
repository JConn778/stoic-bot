"""Tests for the corpus integrity checks.

Each check is exercised against a deliberately broken corpus, because a
verifier that cannot fail is worth nothing.
"""

import pytest

from stoic.corpus import CorpusStore
from stoic.corpus.models import Passage, make_passage_id
from stoic.ingest.verify import (
    _format_runs,
    _missing,
    check_search_index,
    check_numbering_gaps,
    check_passage_text,
    check_reference_format,
    check_retrieval,
    check_source_links,
    run_checks,
)

# Vocabulary spread across the synthetic corpus so the retrieval probe has
# something to find. The sentences are invented; only the shape matters here.
THEMES = [
    "anger and insult and how a person is provoked by another",
    "death and what it means to be mortal and to grieve a loss",
    "fortune and chance and what providence hands to a person",
    "opinion and judgment and the assent a person gives to appearances",
    "time and the shortness of life and the present moment",
    "wealth and poverty and the possessions a person happens to hold",
]


def _text(work: str, index: int) -> str:
    return (
        f"SYNTHETIC FIXTURE for {work} number {index}. "
        f"Concerning {THEMES[index % len(THEMES)]}."
    )


def build_complete_corpus() -> CorpusStore:
    """A corpus with the shape a clean ingestion would produce."""
    store = CorpusStore.in_memory()
    passages: list[Passage] = []

    def add(work_id, author_id, locus, index):
        passages.append(
            Passage(
                id=make_passage_id(work_id, locus),
                work_id=work_id,
                author_id=author_id,
                locus=locus,
                part=0,
                text=_text(work_id, index),
                source_url=f"https://en.wikisource.org/wiki/SYNTHETIC/{work_id}/{locus}",
            )
        )

    counter = 0
    for book in range(1, 13):  # Meditations: 12 books
        for section in range(1, 41):
            add("meditations", "marcus_aurelius", f"{book}.{section}", counter)
            counter += 1
    for book, chapters in ((1, 30), (2, 26), (3, 26), (4, 13)):  # Discourses
        for chapter in range(1, chapters + 1):
            add("discourses", "epictetus", f"{book}.{chapter}", counter)
            counter += 1
    for chapter in range(1, 54):  # Enchiridion
        add("enchiridion", "epictetus", str(chapter), counter)
        counter += 1
    for letter in range(1, 125):  # Seneca's letters
        add("letters", "seneca", str(letter), counter)
        counter += 1

    store.add_passages(passages)
    store.finalize()
    return store


@pytest.fixture
def corpus():
    return build_complete_corpus()


def _as_real_corpus(corpus, tmp_path):
    """Write the fixture to disk with the provenance a real build records."""
    import sqlite3

    corpus.conn.execute(
        "UPDATE passages SET source_url = replace(source_url, '/SYNTHETIC/', '/')"
    )
    corpus.set_meta("source", "en.wikisource.org")
    corpus.finalize()
    path = tmp_path / "corpus.sqlite3"
    disk = sqlite3.connect(str(path))
    corpus.conn.backup(disk)
    disk.commit()
    disk.close()
    return path


def test_a_clean_corpus_passes_every_check(corpus, tmp_path):
    """A clean corpus now includes provenance: it must have been built from the
    source texts, not assembled from fixtures."""
    _as_real_corpus(corpus, tmp_path)
    failures = [c for c in run_checks(corpus) if not c.ok]
    assert failures == [], [f"{c.name}: {c.detail}" for c in failures]


def test_missing_letter_is_reported_as_a_gap(corpus):
    corpus.conn.execute("DELETE FROM passages WHERE work_id='letters' AND locus='63'")
    corpus.finalize()
    checks = {c.name: c for c in check_numbering_gaps(corpus)}
    letters = checks["numbering · Moral Letters to Lucilius"]
    assert not letters.ok
    assert "63" in letters.detail


def test_a_run_of_missing_sections_is_reported_compactly(corpus):
    corpus.conn.execute(
        "DELETE FROM passages WHERE work_id='meditations' AND locus IN ('4.7','4.8','4.9')"
    )
    corpus.finalize()
    meditations = next(
        c for c in check_numbering_gaps(corpus) if c.name.endswith("Meditations")
    )
    assert not meditations.ok
    assert "book 4 missing 7-9" in meditations.detail


def test_a_whole_missing_book_is_reported(corpus):
    corpus.conn.execute("DELETE FROM passages WHERE work_id='discourses' AND locus LIKE '3.%'")
    corpus.finalize()
    discourses = next(
        c for c in check_numbering_gaps(corpus) if "Discourses" in c.name
    )
    assert not discourses.ok
    assert "books 3" in discourses.detail


def test_a_passage_appended_without_reindexing_is_caught(corpus):
    # The silent failure: the row exists and is counted, but no search will
    # ever reach it, so the bot simply never cites it.
    corpus.conn.execute(
        "INSERT INTO passages (id, work_id, author_id, locus, part, ordinal, text, source_url)"
        " VALUES ('letters:125','letters','seneca','125',0,9999,"
        "'SYNTHETIC FIXTURE concerning unicornistic vocabulary.','https://example.org/x')"
    )
    check = check_search_index(corpus)
    assert not check.ok, "an unindexed passage must not pass verification"
    assert "stale" in check.detail


def test_row_counts_alone_would_not_have_caught_it(corpus):
    """Guards the reason check_search_index does a round trip rather than a count."""
    before = corpus.conn.execute("SELECT COUNT(*) AS n FROM passages_fts").fetchone()["n"]
    corpus.conn.execute(
        "INSERT INTO passages (id, work_id, author_id, locus, part, ordinal, text, source_url)"
        " VALUES ('letters:125','letters','seneca','125',0,9999,"
        "'SYNTHETIC FIXTURE concerning unicornistic vocabulary.','https://example.org/x')"
    )
    after = corpus.conn.execute("SELECT COUNT(*) AS n FROM passages_fts").fetchone()["n"]
    # COUNT(*) on an external-content FTS table reads the content table, so it
    # rises with the unindexed insert and can never reveal the problem.
    assert after == before + 1
    assert not check_search_index(corpus).ok


def test_rebuilding_the_index_restores_searchability(corpus):
    corpus.conn.execute(
        "INSERT INTO passages (id, work_id, author_id, locus, part, ordinal, text, source_url)"
        " VALUES ('letters:125','letters','seneca','125',0,9999,"
        "'SYNTHETIC FIXTURE concerning unicornistic vocabulary.','https://example.org/x')"
    )
    assert not check_search_index(corpus).ok
    corpus.finalize()
    assert check_search_index(corpus).ok


def test_an_empty_index_fails_retrieval_outright(corpus):
    corpus.conn.execute("DELETE FROM passages_fts")
    check = check_retrieval(corpus)
    assert not check.ok
    assert "not working" in check.detail


def test_malformed_reference_is_caught(corpus):
    # A Meditations locus must be book.section; a bare number would not resolve.
    corpus.conn.execute("UPDATE passages SET locus='99' WHERE id='meditations:4.7'")
    check = check_reference_format(corpus)
    assert not check.ok
    assert "Meditations" in check.detail


def test_missing_source_link_is_caught(corpus):
    corpus.conn.execute("UPDATE passages SET source_url='' WHERE id='letters:1'")
    check = check_source_links(corpus)
    assert not check.ok


def test_truncated_passage_is_caught(corpus):
    corpus.conn.execute("UPDATE passages SET text='too short' WHERE id='letters:1'")
    check = check_passage_text(corpus)
    assert not check.ok
    assert "empty or near-empty" in check.detail


@pytest.mark.parametrize(
    "numbers,expected",
    [([], ""), ([3], "3"), ([7, 8, 9], "7-9"), ([3, 7, 8, 9, 12], "3, 7-9, 12")],
)
def test_gap_lists_render_as_compact_runs(numbers, expected):
    assert _format_runs(numbers) == expected


def test_missing_finds_holes_in_a_run_from_one():
    assert _missing({1, 2, 4, 5}) == [3]
    assert _missing({1, 2, 3}) == []
    assert _missing(set()) == []
    # A run that starts late is missing everything before it.
    assert _missing({3, 4}) == [1, 2]


def test_a_corpus_without_provenance_is_refused_for_sign_off(corpus, capsys, tmp_path):
    """Checking placeholder text against a real edition certifies nothing, and
    the mismatch looks exactly like a parser bug. It must be impossible."""
    import sqlite3

    from stoic.ingest.__main__ import main

    path = tmp_path / "fixture.sqlite3"
    disk = sqlite3.connect(str(path))
    corpus.conn.backup(disk)
    disk.commit()
    disk.close()

    assert main(["--corpus", str(path), "sample"]) == 2
    out = capsys.readouterr().out
    assert "NOT A REAL CORPUS" in out
    assert "make setup" in out
    # It must not print anything that could be mistaken for a checklist.
    assert "[ ] text appears at this reference" not in out


def test_verify_reports_provenance(corpus, tmp_path):
    from stoic.ingest.verify import check_provenance

    assert not check_provenance(corpus).ok
    _as_real_corpus(corpus, tmp_path)
    assert check_provenance(corpus).ok


def test_sample_pairs_every_passage_with_its_source(corpus, capsys, tmp_path):
    """The spot-check is the only way the numbering can be validated, so the
    command must always print a reference and a resolvable link together."""
    from stoic.ingest.__main__ import main

    path = _as_real_corpus(corpus, tmp_path)
    assert main(["--corpus", str(path), "sample", "--count", "8", "--seed", "3"]) == 0
    out = capsys.readouterr().out

    # One block per work, each with a reference, a link and a checkbox.
    for title in ("Meditations", "The Discourses of Epictetus",
                  "The Encheiridion, or Manual", "Moral Letters to Lucilius"):
        assert title in out, f"{title} missing from the spot check"
    assert out.count("[ ] text appears at this reference in the source") >= 4
    assert "https://" in out
    assert "You are checking the NUMBERING" in out


def test_sample_is_reproducible_by_seed(corpus, capsys, tmp_path):
    from stoic.ingest.__main__ import main

    path = _as_real_corpus(corpus, tmp_path)
    main(["--corpus", str(path), "sample", "--seed", "5"])
    first = capsys.readouterr().out
    main(["--corpus", str(path), "sample", "--seed", "5"])
    assert capsys.readouterr().out == first
