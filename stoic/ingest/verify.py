"""Integrity checks on a built corpus.

`make setup` can succeed loudly and still leave you with something subtly
wrong: a letter that failed to parse and left a hole in the numbering, a
full-text index that was never rebuilt, a locus in a shape that will not
resolve against the printed edition. Each of those degrades the product
silently — the bot simply never cites the missing material, or never cites
anything at all — so they are checked explicitly rather than assumed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from stoic import catalog, retrieval
from stoic.corpus import CorpusStore

# Themes any Stoic corpus covers. Used only to prove retrieval is wired up:
# if the full-text index is broken, every one of these returns nothing.
RETRIEVAL_PROBES = ("anger", "death", "fortune", "opinion", "time")
# Low enough to catch a truncated or empty parse, but not so high that it
# flags a genuinely terse section: Meditations 7.9 is "Straight of itself, not
# made straight." — 38 characters and complete.
MIN_PASSAGE_CHARS = 15

# A real build records where the text came from. Test and demo corpora do not,
# and their URLs are obviously synthetic. Signing off a corpus that was never
# built from the source texts would certify nothing, so provenance is checked
# before anything else.
KNOWN_SOURCES = {"en.wikisource.org", "gutenberg.org+standardebooks.org"}


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


def _plural(count: int, singular: str, plural: str) -> str:
    return singular if count == 1 else plural


def _format_runs(numbers: list[int]) -> str:
    """Render [3, 7, 8, 9] as '3, 7-9' so a long gap list stays readable."""
    if not numbers:
        return ""
    runs: list[tuple[int, int]] = []
    start = previous = numbers[0]
    for value in numbers[1:]:
        if value == previous + 1:
            previous = value
            continue
        runs.append((start, previous))
        start = previous = value
    runs.append((start, previous))
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


def _missing(present: set[int]) -> list[int]:
    """Numbers absent from a run that should be contiguous from 1."""
    if not present:
        return []
    return sorted(set(range(1, max(present) + 1)) - present)


def _loci_by_work(store: CorpusStore) -> dict[str, set[str]]:
    rows = store.conn.execute("SELECT DISTINCT work_id, locus FROM passages").fetchall()
    grouped: dict[str, set[str]] = {}
    for row in rows:
        grouped.setdefault(row["work_id"], set()).add(row["locus"])
    return grouped


def check_provenance(store: CorpusStore) -> Check:
    """Was this corpus actually built from the source texts?"""
    source = store.get_meta("source")
    rows = store.query("SELECT source_url FROM passages LIMIT 40")
    synthetic = [r["source_url"] for r in rows if "/SYNTHETIC/" in r["source_url"] or "FIXTURE" in r["source_url"]]

    if synthetic:
        return Check(
            "provenance",
            False,
            f"{len(synthetic)} of {len(rows)} sampled passages carry placeholder "
            "source URLs. This is test or demo data, not a built corpus",
        )
    if source not in KNOWN_SOURCES:
        return Check(
            "provenance",
            False,
            f"corpus records source {source!r}, which is not a known edition "
            "source. It was not produced by a real build",
        )
    return Check("provenance", True, f"built from {source}")


def check_search_index(store: CorpusStore, sample_size: int = 25) -> Check:
    """The most damaging silent failure: passages present but not searchable.

    Retrieval reads only the full-text index, so a passage missing from it is
    invisible — the bot simply never cites it, and nothing looks broken.

    Counting rows cannot detect this. `passages_fts` is an external-content
    table, so COUNT(*) reads the content table and always agrees with itself;
    FTS5's own integrity-check does not notice either. The only reliable test
    is a round trip: take a word out of a passage and ask the index whether it
    leads back to that exact row.
    """
    rowids = [r["rowid"] for r in store.conn.execute("SELECT rowid FROM passages ORDER BY rowid")]
    if not rowids:
        return Check("search index", False, "the corpus is empty")

    # Evenly spaced, plus the last row — appended rows are precisely what a
    # forgotten index rebuild leaves behind.
    step = max(1, len(rowids) // sample_size)
    sample = sorted({*rowids[::step], rowids[-1]})

    unreachable = 0
    for rowid in sample:
        row = store.conn.execute(
            "SELECT text FROM passages WHERE rowid = ?", (rowid,)
        ).fetchone()
        term = _distinctive_term(row["text"])
        if term is None:
            continue
        found = store.conn.execute(
            "SELECT COUNT(*) AS n FROM passages_fts"
            " WHERE passages_fts MATCH ? AND rowid = ?",
            (f'"{term}"', rowid),
        ).fetchone()["n"]
        if not found:
            unreachable += 1

    if unreachable:
        return Check(
            "search index",
            False,
            f"{unreachable} of {len(sample)} sampled passages are not searchable; "
            "the index is stale — rerun `make setup` to rebuild it",
        )
    return Check(
        "search index",
        True,
        f"{len(sample)} sampled passages all reachable by search",
    )


def _distinctive_term(text: str) -> str | None:
    """The longest alphabetic word in a passage: least likely to be a stopword."""
    words = re.findall(r"[A-Za-z]{4,}", text)
    return max(words, key=len) if words else None


def check_source_links(store: CorpusStore) -> Check:
    bad = store.conn.execute(
        "SELECT COUNT(*) AS n FROM passages WHERE source_url NOT LIKE 'https://%'"
    ).fetchone()["n"]
    if bad:
        return Check(
            "source links",
            False,
            f"{bad} {_plural(bad, 'passage has', 'passages have')} no usable source URL",
        )
    return Check("source links", True, "every passage links back to its source")


def check_reference_format(store: CorpusStore) -> Check:
    problems = []
    for work_id, loci in _loci_by_work(store).items():
        try:
            pattern = re.compile(catalog.work(work_id).locus_pattern)
        except KeyError:
            problems.append(f"{work_id}: not in the catalogue")
            continue
        malformed = sorted(l for l in loci if not pattern.match(l))
        if malformed:
            problems.append(
                f"{catalog.work(work_id).title}: {len(malformed)} malformed "
                f"(e.g. {', '.join(malformed[:3])})"
            )
    if problems:
        return Check("reference format", False, "; ".join(problems))
    return Check("reference format", True, "every reference matches its citation format")


def check_numbering_gaps(store: CorpusStore) -> list[Check]:
    """A hole in the numbering means a page failed to parse and nobody noticed."""
    checks: list[Check] = []
    for work_id, loci in sorted(_loci_by_work(store).items()):
        title = catalog.work(work_id).title
        parsed: list[tuple[int, ...]] = []
        for locus in loci:
            try:
                parsed.append(tuple(int(part) for part in locus.split(".")))
            except ValueError:
                continue  # already reported by the reference-format check
        if not parsed:
            checks.append(Check(f"numbering · {title}", False, "no usable references"))
            continue

        top = {p[0] for p in parsed}
        gaps = _missing(top)
        label = "books" if len(parsed[0]) > 1 else "entries"
        if gaps:
            checks.append(
                Check(
                    f"numbering · {title}",
                    False,
                    f"missing {label} {_format_runs(gaps)}",
                )
            )
            continue

        # Two-level works: check each book's internal run as well.
        inner_problems = []
        if len(parsed[0]) > 1:
            for book in sorted(top):
                inner = {p[1] for p in parsed if p[0] == book}
                inner_gaps = _missing(inner)
                if inner_gaps:
                    inner_problems.append(f"book {book} missing {_format_runs(inner_gaps)}")
        if inner_problems:
            checks.append(Check(f"numbering · {title}", False, "; ".join(inner_problems)))
        else:
            checks.append(
                Check(
                    f"numbering · {title}",
                    True,
                    f"1-{max(top)} complete, no gaps",
                )
            )
    return checks


def check_passage_text(store: CorpusStore) -> Check:
    thin = store.conn.execute(
        "SELECT COUNT(*) AS n FROM passages WHERE length(trim(text)) < ?",
        (MIN_PASSAGE_CHARS,),
    ).fetchone()["n"]
    if thin:
        return Check(
            "passage text",
            False,
            f"{thin} {_plural(thin, 'passage is', 'passages are')} empty or near-empty",
        )
    return Check("passage text", True, "no empty or truncated passages")


def check_section_lengths(store: CorpusStore) -> Check:
    """Catch a missed division marker, which is invisible in every other check.

    A skipped marker does not leave a gap - the numbering stays consecutive -
    and it does not leave empty text. It leaves one section carrying the words
    of several, so a quotation from what should be 6.30 is cited as 6.22, and
    the quotation checker happily confirms it, because those words *are* in the
    passage named. The reference is simply wrong, which is the one failure this
    project cannot detect after the fact. Hence a tripwire here, at build time.

    This is how the Gutenberg Meditations was found to be filing its appendix,
    its glossary and Project Gutenberg's own licence under "Meditations 12.3".
    """
    rows = [
        row
        for row in store.conn.execute(
            "SELECT work_id, locus, COUNT(*) AS parts FROM passages "
            "GROUP BY work_id, locus ORDER BY parts DESC"
        )
        if row["work_id"] in catalog.WORKS
        and row["parts"] > catalog.work(row["work_id"]).max_parts_per_locus
    ]
    if rows:
        worst = "; ".join(
            f"{catalog.format_reference(r['work_id'], r['locus'])} in {r['parts']} parts"
            for r in rows[:4]
        )
        return Check(
            "section lengths",
            False,
            f"{len(rows)} {_plural(len(rows), 'section runs', 'sections run')} "
            f"long enough to suggest a missed division marker: {worst}",
        )
    return Check("section lengths", True, "no section long enough to suggest a missed marker")


def check_retrieval(store: CorpusStore) -> Check:
    """Prove search actually returns something, end to end."""
    hits = {probe: len(retrieval.retrieve(store, probe, limit=3).hits) for probe in RETRIEVAL_PROBES}
    answered = [probe for probe, count in hits.items() if count]
    if len(answered) * 2 < len(RETRIEVAL_PROBES):
        return Check(
            "retrieval",
            False,
            f"only {len(answered)}/{len(RETRIEVAL_PROBES)} sample themes returned "
            "anything; search is not working against this corpus",
        )
    return Check(
        "retrieval",
        True,
        f"{len(answered)}/{len(RETRIEVAL_PROBES)} sample themes return passages",
    )


def check_expected_size(store: CorpusStore) -> list[Check]:
    checks = []
    for work_id, work in catalog.WORKS.items():
        count = store.count(work_id)
        if count == 0:
            checks.append(Check(f"coverage · {work.title}", False, "not ingested at all"))
        elif count < work.expected_min_passages:
            checks.append(
                Check(
                    f"coverage · {work.title}",
                    False,
                    f"{count} passages, expected at least {work.expected_min_passages}",
                )
            )
        else:
            checks.append(Check(f"coverage · {work.title}", True, f"{count} passages"))
    return checks


def run_checks(store: CorpusStore) -> list[Check]:
    """Every check, in the order they are worth reading."""
    checks: list[Check] = []
    checks.append(check_provenance(store))
    checks.extend(check_expected_size(store))
    checks.append(check_search_index(store))
    checks.append(check_retrieval(store))
    checks.append(check_reference_format(store))
    checks.extend(check_numbering_gaps(store))
    checks.append(check_source_links(store))
    checks.append(check_passage_text(store))
    checks.append(check_section_lengths(store))
    return checks
