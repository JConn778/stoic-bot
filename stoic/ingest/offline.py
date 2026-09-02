"""Build the corpus from locally cloned public-domain editions.

Wikisource is unreachable from some environments, and two better sources are
available as git repositories: Project Gutenberg texts (via GITenberg) and
Standard Ebooks' curated XHTML.

Choosing an edition is not a matter of convenience. The Standard Ebooks
Meditations carries George Long's translation but no canonical section
numbers — its paragraphs do not map one-to-one onto Long's sections, and
numbering by position puts "Take away thy opinion" at 4.8 when it is
canonically 4.7. Every citation in the work would be quietly wrong. That
edition is therefore unusable here, however good its text.

The editions below were chosen because each carries the numbering its
citations depend on, and each names its translator in its own text.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path

from stoic.catalog import to_int
from stoic.ingest.parsers import StructureError, WorkPassages, _emit


@dataclass(frozen=True)
class LocalSource:
    work_id: str
    author_id: str
    repo: str          # clone URL
    checkout: str      # where it lands on disk
    kind: str          # "gutenberg-text" | "standard-ebooks"


SOURCES: dict[str, LocalSource] = {
    "meditations": LocalSource(
        work_id="meditations",
        author_id="marcus_aurelius",
        repo="https://github.com/GITenberg/Meditations_2680",
        checkout="gitenberg-meditations",
        kind="gutenberg-text",
    ),
    "discourses": LocalSource(
        work_id="discourses",
        author_id="epictetus",
        repo="https://github.com/standardebooks/epictetus_discourses_george-long",
        checkout="standardebooks/epictetus",
        kind="standard-ebooks",
    ),
    # One repository, twelve works: each dialogue is cited under its own name,
    # so each is a work, but they are published together.
    "seneca_dialogues": LocalSource(
        work_id="seneca_dialogues",
        author_id="seneca",
        repo="https://github.com/standardebooks/seneca_dialogues_aubrey-stewart",
        checkout="standardebooks/seneca",
        kind="standard-ebooks",
    ),
}

# work id -> the file in that edition holding it.
SENECA_FILES: dict[str, str] = {
    "seneca_anger": "on-anger",
    "seneca_benefits": "on-benefits",
    "seneca_clemency": "on-clemency",
    "seneca_happy_life": "on-a-happy-life",
    "seneca_leisure": "on-leisure",
    "seneca_peace_of_mind": "on-peace-of-mind",
    "seneca_providence": "on-providence",
    "seneca_firmness": "on-the-firmness-of-the-wise-person",
    "seneca_shortness_of_life": "on-the-shortness-of-life",
    "seneca_helvia": "to-helvia-on-consolation",
    "seneca_marcia": "to-marcia-on-consolation",
    "seneca_polybius": "to-polybius-on-consolation",
}

SENECA_URL = "https://standardebooks.org/ebooks/seneca/dialogues/aubrey-stewart"

BOOK_WORDS = {
    "FIRST": 1, "SECOND": 2, "THIRD": 3, "FOURTH": 4, "FIFTH": 5, "SIXTH": 6,
    "SEVENTH": 7, "EIGHTH": 8, "NINTH": 9, "TENTH": 10, "ELEVENTH": 11, "TWELFTH": 12,
}

GUTENBERG_BOOK = re.compile(r"^THE (\w+) BOOK\s*$", re.MULTILINE)
# Gutenberg sets some section markers mid-line, after the previous section's
# closing sentence ("...and desires. V. For not observing..."), so anchoring to
# line starts loses them. Matching anywhere instead would pick up the pronoun
# "I" ending a sentence, so candidates are filtered by sequence below.
# A lowercase word may follow the marker - book 12 has "IV. how come it to pass"
# - and requiring a capital here cost that book its last thirty-three sections,
# because the sequence filter below stops dead at the first marker it cannot
# see. Letting any letter follow is safe precisely because of that filter: a
# candidate is used only when it is the next number expected, so a stray "I."
# ending a sentence still cannot become a section.
GUTENBERG_SECTION = re.compile(
    r"(?:^|(?<=[.?!])\s)([IVXLC]+)\.\s+(?=[A-Za-z\u201c])", re.MULTILINE
)

# Where Marcus stops and the edition's own apparatus begins. Without this the
# last book runs to the end of the file and swallows the appendix, the notes,
# the glossary and Project Gutenberg's licence - all of it filed under
# "Meditations 12.3", all of it citable, none of it Marcus.
GUTENBERG_APPARATUS = re.compile(
    r"^(APPENDIX|NOTES|GLOSSARY|End of the Project Gutenberg)", re.MULTILINE
)


def strip_tags(fragment: str) -> str:
    fragment = re.sub(
        r"<a[^>]*epub:type=\"noteref\"[^>]*>.*?</a>", "", fragment, flags=re.S
    )
    fragment = re.sub(r"<[^>]+>", "", fragment)
    return html.unescape(re.sub(r"\s+", " ", fragment)).strip()


def parse_gutenberg_meditations(text: str, source_url: str) -> WorkPassages:
    """Books are worded headings; sections are roman numerals at line start."""
    result = WorkPassages(work_id="meditations")
    apparatus = GUTENBERG_APPARATUS.search(text)
    body_end = apparatus.start() if apparatus else len(text)
    marks = list(GUTENBERG_BOOK.finditer(text))
    if len(marks) < 12:
        raise StructureError(
            f"meditations: found {len(marks)} book headings, expected 12. "
            "Refusing to guess book boundaries."
        )

    for index, mark in enumerate(marks):
        book = BOOK_WORDS.get(mark.group(1).upper())
        if book is None:
            raise StructureError(f"meditations: unrecognised book heading {mark.group(0)!r}")
        end = marks[index + 1].start() if index + 1 < len(marks) else body_end
        body = text[mark.end():end]

        # Accept a candidate only when it is the next number in sequence. The
        # sections ascend from I, so this rejects a sentence-final "I." while
        # still catching markers set mid-line — and it cannot silently
        # renumber, because a marker that is not next is simply not a marker.
        accepted: list[tuple[int, int, int]] = []   # (number, start, end)
        expected = 1
        for sec in GUTENBERG_SECTION.finditer(body):
            number = to_int(sec.group(1))
            if number == expected:
                accepted.append((number, sec.start(), sec.end()))
                expected += 1
        if not accepted:
            raise StructureError(f"meditations: book {book} carried no numbered sections")

        for pos, (number, _, marker_end) in enumerate(accepted):
            stop = accepted[pos + 1][1] if pos + 1 < len(accepted) else len(body)
            passage = re.sub(r"\s+", " ", body[marker_end:stop]).strip()
            if passage:
                _emit(
                    result,
                    work_id="meditations",
                    author_id="marcus_aurelius",
                    locus=f"{book}.{number}",
                    text=passage,
                    source_url=source_url,
                )
    return result


def parse_standard_ebooks_discourses(book_file: Path, book: int, source_url: str) -> WorkPassages:
    """Chapters are <h3> roman ordinals; their paragraphs follow until the next."""
    result = WorkPassages(work_id="discourses")
    raw = book_file.read_text(encoding="utf-8")
    parts = re.split(r'<h3[^>]*z3998:roman[^>]*>(.*?)</h3>', raw, flags=re.S)
    if len(parts) < 3:
        raise StructureError(
            f"discourses: no roman chapter headings in {book_file.name}. "
            "Refusing to guess chapter boundaries."
        )

    for i in range(1, len(parts), 2):
        chapter = to_int(strip_tags(parts[i]))
        if chapter is None:
            continue
        body = parts[i + 1] if i + 1 < len(parts) else ""
        paragraphs = [strip_tags(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", body, re.S)]
        joined = " ".join(p for p in paragraphs if p)
        if joined:
            _emit(
                result,
                work_id="discourses",
                author_id="epictetus",
                locus=f"{book}.{chapter}",
                text=joined,
                source_url=source_url,
            )
    return result


# Standard Ebooks numbers every division in the markup itself:
#
#   <section id="on-anger-book-2" epub:type="chapter">
#     <section id="on-anger-book-2-chapter-14" epub:type="z3998:subchapter">
#
# so "On Anger 2.14" is read off the file rather than inferred from position.
# That is the whole reason this edition is usable and the Standard Ebooks
# Meditations is not: numbering that has to be counted can be counted wrong,
# and a citation that is quietly off by one is worse than no citation.
SENECA_SECTION = re.compile(
    r'<section id="([a-z0-9-]+?)-(?:book-(\d+)-)?chapter-(\d+)"[^>]*>', re.I
)


def parse_seneca_dialogue(path: Path, work_id: str, source_url: str) -> WorkPassages:
    """One dialogue. Chapters are sections whose id carries the canonical number."""
    result = WorkPassages(work_id=work_id)
    raw = path.read_text(encoding="utf-8")
    marks = list(SENECA_SECTION.finditer(raw))
    if not marks:
        raise StructureError(
            f"{work_id}: no numbered chapter sections in {path.name}. "
            "Refusing to guess chapter boundaries."
        )

    for index, mark in enumerate(marks):
        book, chapter = mark.group(2), mark.group(3)
        locus = f"{book}.{chapter}" if book else chapter
        end = marks[index + 1].start() if index + 1 < len(marks) else len(raw)
        body = raw[mark.end():end]
        paragraphs = [strip_tags(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", body, re.S)]
        joined = " ".join(p for p in paragraphs if p)
        if joined:
            _emit(
                result,
                work_id=work_id,
                author_id="seneca",
                locus=locus,
                text=joined,
                source_url=source_url,
            )
    return result


def ensure_checkouts(checkout_root: Path) -> None:
    """Clone the editions if they are not already present. Shallow, read-only."""
    import subprocess

    for source in SOURCES.values():
        target = checkout_root / source.checkout
        if (target / ".git").is_dir():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f"  fetching {source.work_id} from {source.repo}…")
        result = subprocess.run(
            ["git", "clone", "--quiet", "--depth", "1", source.repo, str(target)],
            env={"GIT_LFS_SKIP_SMUDGE": "1", "PATH": "/usr/bin:/bin:/usr/local/bin"},
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise StructureError(
                f"{source.work_id}: could not clone {source.repo}\n{result.stderr.strip()}"
            )


def build_from_local(corpus_path: Path, checkout_root: Path) -> dict[str, int]:
    """Parse the cloned editions into the corpus. Returns passages per work."""
    from stoic.corpus import CorpusStore

    store = CorpusStore.create(corpus_path)
    counts: dict[str, int] = {}

    med_file = checkout_root / SOURCES["meditations"].checkout / "2680.txt"
    if not med_file.is_file():
        raise StructureError(f"meditations: no checkout at {med_file}")
    parsed = parse_gutenberg_meditations(
        med_file.read_text(encoding="utf-8", errors="replace"),
        "https://www.gutenberg.org/ebooks/2680",
    )
    counts["meditations"] = store.replace_work("meditations", parsed.passages)

    disc_root = checkout_root / SOURCES["discourses"].checkout / "src/epub/text"
    all_disc = []
    for book in range(1, 5):
        book_file = disc_root / f"book-{book}.xhtml"
        if not book_file.is_file():
            raise StructureError(f"discourses: missing {book_file}")
        all_disc.extend(
            parse_standard_ebooks_discourses(
                book_file,
                book,
                "https://standardebooks.org/ebooks/epictetus/discourses/george-long",
            ).passages
        )
    counts["discourses"] = store.replace_work("discourses", all_disc)

    seneca_root = checkout_root / SOURCES["seneca_dialogues"].checkout / "src/epub/text"
    for work_id, stem in SENECA_FILES.items():
        path = seneca_root / f"{stem}.xhtml"
        if not path.is_file():
            raise StructureError(f"{work_id}: missing {path}")
        parsed = parse_seneca_dialogue(path, work_id, SENECA_URL)
        counts[work_id] = store.replace_work(work_id, parsed.passages)

    from datetime import datetime, timezone

    store.set_meta("built_at", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    # Record where the text actually came from. Naming the wrong source would
    # defeat the provenance check that exists to prevent exactly that.
    store.set_meta("source", "gutenberg.org+standardebooks.org")
    store.finalize()
    store.close()
    return counts
