"""Drive the corpus build: discover source pages, parse them, store passages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from stoic import catalog
from stoic.catalog import Work, to_int
from stoic.corpus import CorpusStore
from stoic.ingest import parsers
from stoic.ingest.htmlblocks import extract_blocks
from stoic.ingest.parsers import StructureError, WorkPassages
from stoic.ingest.wikisource import SourceUnavailable, WikisourceClient


@dataclass
class WorkReport:
    work_id: str
    passages: int = 0
    divisions: int = 0
    pages_seen: int = 0
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.passages > 0 and not self.problems


def _subpage_remainder(title: str, root: str) -> str:
    prefix = f"{root}/"
    return title[len(prefix):] if title.startswith(prefix) else ""


def _matching_subpages(client: WikisourceClient, work: Work) -> list[tuple[str, re.Match]]:
    """Source pages belonging to this work, with their captured division number."""
    pattern = re.compile(work.subpage_pattern, re.IGNORECASE)
    found = []
    for title in client.subpages(work.wikisource_root):
        remainder = _subpage_remainder(title, work.wikisource_root)
        match = pattern.match(remainder)
        if match:
            found.append((title, match))
    return found


def ingest_work(client: WikisourceClient, work: Work) -> tuple[WorkPassages, WorkReport]:
    """Fetch and parse every source page for one work."""
    report = WorkReport(work_id=work.id)
    combined = WorkPassages(work_id=work.id)
    try:
        pages = _matching_subpages(client, work)
    except SourceUnavailable as exc:
        report.problems.append(f"could not list source pages: {exc}")
        return combined, report

    if not pages:
        report.problems.append(
            f"no source pages matched {work.subpage_pattern!r} under "
            f"{work.wikisource_root!r}"
        )
        return combined, report

    for title, match in pages:
        report.pages_seen += 1
        url = client.page_url(title)
        try:
            blocks = extract_blocks(client.page_html(title))
        except SourceUnavailable as exc:
            report.problems.append(f"{title}: {exc}")
            continue

        division = to_int(match.group(1)) if match.groups() else None
        try:
            parsed = _parse_page(work, blocks, url, division)
        except StructureError as exc:
            report.problems.append(str(exc))
            continue

        combined.passages.extend(parsed.passages)
        combined.divisions |= parsed.divisions

    report.passages = len(combined.passages)
    report.divisions = len(combined.divisions)
    return combined, report


def _parse_page(work: Work, blocks, url: str, division: int | None) -> WorkPassages:
    author_id = work.author_id
    if work.id == "meditations":
        if division is None:
            raise StructureError("meditations: could not read a book number")
        return parsers.parse_numbered_sections(
            blocks,
            work_id=work.id,
            author_id=author_id,
            source_url=url,
            locus_prefix=f"{division}.",
        )
    if work.id == "discourses":
        if division is None:
            raise StructureError("discourses: could not read a book number")
        return parsers.parse_chapters(
            blocks,
            work_id=work.id,
            author_id=author_id,
            source_url=url,
            book_number=division,
        )
    if work.id == "enchiridion":
        return parsers.parse_numbered_sections(
            blocks, work_id=work.id, author_id=author_id, source_url=url
        )
    if work.id == "letters":
        if division is None:
            raise StructureError("letters: could not read a letter number")
        return parsers.parse_whole_unit(
            blocks,
            work_id=work.id,
            author_id=author_id,
            source_url=url,
            locus=str(division),
        )
    raise StructureError(f"no parser registered for work {work.id!r}")


def check_expectations(work: Work, report: WorkReport) -> list[str]:
    """Tripwire: flag a build that silently produced the wrong shape.

    The built corpus is always the source of truth. These expectations exist
    only to make a broken parse loud instead of quiet.
    """
    problems = []
    if work.expected_divisions and report.divisions:
        if work.id == "meditations" and report.divisions < 100:
            problems.append(
                f"expected many numbered sections, found {report.divisions}"
            )
        elif work.id in {"discourses", "letters", "enchiridion"}:
            if report.divisions < work.expected_min_passages * 0.8:
                problems.append(
                    f"expected around {work.expected_min_passages} divisions, "
                    f"found {report.divisions}"
                )
    if report.passages < work.expected_min_passages:
        problems.append(
            f"expected at least {work.expected_min_passages} passages, "
            f"found {report.passages}"
        )
    return problems


def build_corpus(
    corpus_path: Path,
    cache_dir: Path,
    *,
    only: list[str] | None = None,
    offline: bool = False,
) -> dict[str, WorkReport]:
    client = WikisourceClient(cache_dir, offline=offline)
    store = CorpusStore.create(corpus_path)
    reports: dict[str, WorkReport] = {}

    work_ids = only or list(catalog.WORKS)
    for work_id in work_ids:
        work = catalog.work(work_id)
        print(f"  fetching {work.title} ({work.translator}, {work.translation_year})…")
        parsed, report = ingest_work(client, work)
        report.problems.extend(check_expectations(work, report))
        if parsed.passages:
            store.replace_work(work_id, parsed.passages)
        reports[work_id] = report
        status = "ok" if report.ok else "PROBLEMS"
        print(
            f"    {status}: {report.passages} passages across "
            f"{report.divisions} divisions from {report.pages_seen} pages"
        )
        for problem in report.problems:
            print(f"      ! {problem}")

    store.set_meta("built_at", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    store.set_meta("source", "en.wikisource.org")
    store.finalize()
    store.close()
    return reports
