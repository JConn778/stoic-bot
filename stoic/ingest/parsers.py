"""Turn extracted blocks into citable passages, or refuse to.

The governing rule: a passage may only carry a canonical locus that the source
text itself supplies. If an edition's numbering cannot be recovered from the
page, the parser raises rather than inventing sequential numbers, because a
confidently-wrong citation is worse than no corpus at all.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from stoic.catalog import to_int
from stoic.corpus.models import Passage, make_passage_id
from stoic.ingest.htmlblocks import Block, split_leading_marker

CHAPTER_HEADING = re.compile(r"^CHAPTER\s+([IVXLC]+|\d+)\b", re.IGNORECASE)

# Long units (a Discourses chapter, a letter of Seneca) are split for retrieval.
CHUNK_TARGET_CHARS = 1100
CHUNK_MAX_CHARS = 1800
MIN_PASSAGE_CHARS = 40


class StructureError(RuntimeError):
    """The source page did not have the structure this parser needs."""


@dataclass
class WorkPassages:
    work_id: str
    passages: list[Passage] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    divisions: set[str] = field(default_factory=set)


def chunk_text(text: str) -> list[str]:
    """Split a long unit into readable chunks on sentence boundaries."""
    text = text.strip()
    if len(text) <= CHUNK_MAX_CHARS:
        return [text] if text else []

    sentences = re.split(r"(?<=[.!?;])\s+", text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= CHUNK_TARGET_CHARS:
            current = f"{current} {sentence}"
        else:
            chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)

    # A single sentence longer than the hard cap still has to be broken up.
    out: list[str] = []
    for chunk in chunks:
        while len(chunk) > CHUNK_MAX_CHARS:
            cut = chunk.rfind(" ", 0, CHUNK_MAX_CHARS)
            cut = cut if cut > 0 else CHUNK_MAX_CHARS
            out.append(chunk[:cut].strip())
            chunk = chunk[cut:].strip()
        if chunk:
            out.append(chunk)
    return out


def _emit(
    result: WorkPassages,
    *,
    work_id: str,
    author_id: str,
    locus: str,
    text: str,
    source_url: str,
) -> None:
    """Chunk one canonical unit and append its passages."""
    pieces = chunk_text(text)
    multi = len(pieces) > 1
    for index, piece in enumerate(pieces, start=1):
        # The minimum length exists to discard stray fragments left by
        # splitting a long unit. A whole section that is simply short is not a
        # fragment — Marcus writes many ("Straight of itself, not made
        # straight." is all of Meditations 7.9) — so it is kept.
        if multi and len(piece) < MIN_PASSAGE_CHARS:
            continue
        if not piece.strip():
            continue
        part = index if multi else 0
        result.passages.append(
            Passage(
                id=make_passage_id(work_id, locus, part),
                work_id=work_id,
                author_id=author_id,
                locus=locus,
                part=part,
                text=piece,
                source_url=source_url,
            )
        )
    result.divisions.add(locus)


def parse_numbered_sections(
    blocks: list[Block],
    *,
    work_id: str,
    author_id: str,
    source_url: str,
    locus_prefix: str = "",
    min_numbered_ratio: float = 0.6,
) -> WorkPassages:
    """Parse a page whose paragraphs each begin with their own section number.

    Used for the Meditations (numbered within each book) and the Enchiridion
    (numbered throughout). Paragraphs continuing an already-numbered section are
    appended to it; a page where too few paragraphs carry numbers is rejected.
    """
    result = WorkPassages(work_id=work_id)
    paragraphs = [b for b in blocks if b.kind == "para"]
    if not paragraphs:
        raise StructureError(f"{work_id}: page had no paragraphs")

    numbered = 0
    current_locus: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        if current_locus and buffer:
            _emit(
                result,
                work_id=work_id,
                author_id=author_id,
                locus=current_locus,
                text=" ".join(buffer),
                source_url=source_url,
            )

    for para in paragraphs:
        marker, remainder = split_leading_marker(para.text)
        if marker is not None and to_int(marker) is not None:
            numbered += 1
            flush()
            number = to_int(marker)
            current_locus = f"{locus_prefix}{number}" if locus_prefix else str(number)
            buffer = [remainder] if remainder else []
        elif current_locus is not None:
            buffer.append(para.text)
        # Text before the first numbered section is front matter; drop it.
    flush()

    ratio = numbered / len(paragraphs)
    if ratio < min_numbered_ratio:
        raise StructureError(
            f"{work_id}: only {numbered}/{len(paragraphs)} paragraphs carried an "
            f"explicit section number ({ratio:.0%}). Refusing to guess numbering - "
            "the upstream page layout has probably changed."
        )
    if not result.passages:
        raise StructureError(f"{work_id}: no sections recovered")
    return result


def parse_chapters(
    blocks: list[Block],
    *,
    work_id: str,
    author_id: str,
    source_url: str,
    book_number: int,
) -> WorkPassages:
    """Parse a Discourses book page, whose chapters are marked by headings."""
    result = WorkPassages(work_id=work_id)
    current_chapter: int | None = None
    buffer: list[str] = []

    def flush() -> None:
        if current_chapter is not None and buffer:
            _emit(
                result,
                work_id=work_id,
                author_id=author_id,
                locus=f"{book_number}.{current_chapter}",
                text=" ".join(buffer),
                source_url=source_url,
            )

    for block in blocks:
        if block.kind == "heading":
            match = CHAPTER_HEADING.match(block.text)
            if match:
                number = to_int(match.group(1))
                if number is not None:
                    flush()
                    current_chapter = number
                    buffer = []
            continue
        if current_chapter is not None:
            # Chapter bodies in this edition are sometimes numbered too; the
            # chapter is the citable unit, so drop any inner marker.
            _, remainder = split_leading_marker(block.text)
            buffer.append(remainder)
    flush()

    if not result.passages:
        raise StructureError(
            f"{work_id}: no CHAPTER headings found on book {book_number}. "
            "Refusing to guess chapter boundaries."
        )
    return result


def parse_whole_unit(
    blocks: list[Block],
    *,
    work_id: str,
    author_id: str,
    source_url: str,
    locus: str,
) -> WorkPassages:
    """Parse a page that is itself one citable unit, e.g. a letter of Seneca."""
    result = WorkPassages(work_id=work_id)
    paragraphs = [b.text for b in blocks if b.kind == "para"]
    if not paragraphs:
        raise StructureError(f"{work_id}: letter {locus} had no paragraphs")
    body = " ".join(
        remainder for remainder in (split_leading_marker(p)[1] for p in paragraphs)
    )
    _emit(
        result,
        work_id=work_id,
        author_id=author_id,
        locus=locus,
        text=body,
        source_url=source_url,
    )
    if not result.passages:
        raise StructureError(f"{work_id}: letter {locus} produced no passages")
    return result
