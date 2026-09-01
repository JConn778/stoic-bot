import pytest

from stoic.ingest.htmlblocks import extract_blocks, split_leading_marker
from stoic.ingest.parsers import (
    StructureError,
    chunk_text,
    parse_chapters,
    parse_numbered_sections,
    parse_whole_unit,
)

URL = "https://en.wikisource.org/wiki/Example"


def blocks_from(html):
    return extract_blocks(html)


def test_extractor_drops_navigation_and_apparatus():
    html = """
    <div id="toc">Contents</div>
    <h2>CHAPTER I<span class="mw-editsection">[edit]</span></h2>
    <p>Real text here<sup class="reference">[1]</sup>.</p>
    <table><tr><td>apparatus</td></tr></table>
    """
    blocks = blocks_from(html)
    assert [b.kind for b in blocks] == ["heading", "para"]
    assert blocks[1].text == "Real text here."
    assert "Contents" not in " ".join(b.text for b in blocks)


def test_split_leading_marker_handles_arabic_and_roman():
    assert split_leading_marker("7. Some sentence") == ("7", "Some sentence")
    assert split_leading_marker("IV. Some Sentence") == ("IV", "Some Sentence")
    assert split_leading_marker("no marker") == (None, "no marker")


def test_numbered_sections_take_their_locus_from_the_source():
    html = (
        "<p>1. First section of the book, long enough to be kept as a passage.</p>"
        "<p>2. Second section of the book, also long enough to survive the filter.</p>"
        "<p>3. Third section of the book, with sufficient length to be stored.</p>"
    )
    result = parse_numbered_sections(
        blocks_from(html),
        work_id="meditations",
        author_id="marcus_aurelius",
        source_url=URL,
        locus_prefix="4.",
    )
    assert [p.locus for p in result.passages] == ["4.1", "4.2", "4.3"]
    assert [p.id for p in result.passages] == [
        "meditations:4.1", "meditations:4.2", "meditations:4.3"
    ]
    assert all(p.source_url == URL for p in result.passages)


def test_unnumbered_paragraphs_are_folded_into_the_preceding_section():
    html = (
        "<p>1. The first numbered section, which is quite long enough to keep.</p>"
        "<p>A continuation paragraph belonging to section one, also long enough.</p>"
        "<p>2. The second numbered section, again long enough to be retained.</p>"
    )
    result = parse_numbered_sections(
        blocks_from(html), work_id="enchiridion", author_id="epictetus", source_url=URL
    )
    assert [p.locus for p in result.passages] == ["1", "2"]
    assert "continuation paragraph" in result.passages[0].text


def test_parser_refuses_to_invent_numbering_when_the_source_has_none():
    html = "".join(
        f"<p>An unnumbered paragraph number {i}, long enough to count as content.</p>"
        for i in range(6)
    )
    with pytest.raises(StructureError) as excinfo:
        parse_numbered_sections(
            blocks_from(html),
            work_id="meditations",
            author_id="marcus_aurelius",
            source_url=URL,
            locus_prefix="4.",
        )
    assert "Refusing to guess" in str(excinfo.value)


def test_chapters_are_keyed_to_their_heading_number():
    html = (
        "<h2>CHAPTER I—Of things in our power</h2>"
        "<p>Body of the first chapter, with enough words to be stored as a passage.</p>"
        "<h2>CHAPTER II—Of anger</h2>"
        "<p>Body of the second chapter, likewise long enough to become a passage.</p>"
    )
    result = parse_chapters(
        blocks_from(html),
        work_id="discourses",
        author_id="epictetus",
        source_url=URL,
        book_number=1,
    )
    assert sorted(p.locus for p in result.passages) == ["1.1", "1.2"]


def test_chapter_parser_refuses_a_page_with_no_chapter_headings():
    html = "<p>Some prose with no chapter heading at all, long enough to matter.</p>"
    with pytest.raises(StructureError):
        parse_chapters(
            blocks_from(html),
            work_id="discourses",
            author_id="epictetus",
            source_url=URL,
            book_number=1,
        )


def test_whole_unit_becomes_one_locus_possibly_split_into_parts():
    body = " ".join(["This is a sentence of the letter."] * 200)
    result = parse_whole_unit(
        blocks_from(f"<p>{body}</p>"),
        work_id="discourses",
        author_id="epictetus",
        source_url=URL,
        locus="1.4",
    )
    assert len(result.passages) > 1, "a long chapter should be chunked"
    assert {p.locus for p in result.passages} == {"1.4"}
    assert [p.part for p in result.passages] == list(range(1, len(result.passages) + 1))
    # The citation the reader sees stays canonical, without the chunk index.
    assert result.passages[0].reference == "Discourses 1.4"


def test_chunking_respects_the_hard_ceiling():
    text = "word " * 3000
    for chunk in chunk_text(text):
        assert len(chunk) <= 1800
