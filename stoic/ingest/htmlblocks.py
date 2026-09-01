"""Convert rendered Wikisource HTML into an ordered list of headings and paragraphs.

Wikisource's rendered HTML is far more stable to parse than raw wikitext, which
is full of templates and transclusions. We only need two block kinds: headings
(which mark canonical divisions such as chapters) and paragraphs (the text).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser

from stoic.textutil import normalize_whitespace

# Containers whose contents are navigation or apparatus, never source text.
SKIP_TAGS = {"script", "style", "sup", "table", "figure", "figcaption"}
SKIP_CLASS_TOKENS = {
    "mw-editsection",
    "reference",
    "reflist",
    "references",
    "toc",
    "navbox",
    "noprint",
    "ws-noexport",
    "header_notes",
    "headertemplate",
    "licenseContainer",
}
HEADING_TAGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
BLOCK_TAGS = {"p", "dd", "dt", "li", "blockquote"}


@dataclass(frozen=True)
class Block:
    kind: str  # "heading" | "para"
    text: str
    level: int = 0


class _BlockExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self._skip_depth = 0
        self._skip_tag: str | None = None
        self._buffer: list[str] = []
        self._current: str | None = None
        self._current_level = 0

    # -- helpers ---------------------------------------------------------

    def _should_skip(self, tag: str, attrs: list[tuple[str, str | None]]) -> bool:
        if tag in SKIP_TAGS:
            return True
        attr_map = dict(attrs)
        classes = set((attr_map.get("class") or "").split())
        if classes & SKIP_CLASS_TOKENS:
            return True
        return (attr_map.get("id") or "") in {"toc", "catlinks", "mw-navigation"}

    def _flush(self) -> None:
        if self._current is None:
            return
        text = normalize_whitespace("".join(self._buffer))
        if text:
            kind = "heading" if self._current in HEADING_TAGS else "para"
            self.blocks.append(Block(kind=kind, text=text, level=self._current_level))
        self._buffer = []
        self._current = None
        self._current_level = 0

    # -- HTMLParser interface --------------------------------------------

    def handle_starttag(self, tag, attrs):
        if self._skip_depth:
            if tag == self._skip_tag:
                self._skip_depth += 1
            return
        if self._should_skip(tag, attrs):
            self._skip_depth = 1
            self._skip_tag = tag
            return
        if tag in HEADING_TAGS or tag in BLOCK_TAGS:
            self._flush()
            self._current = tag
            self._current_level = HEADING_TAGS.get(tag, 0)
        elif tag == "br" and self._current:
            self._buffer.append(" ")

    def handle_endtag(self, tag):
        if self._skip_depth:
            if tag == self._skip_tag:
                self._skip_depth -= 1
                if self._skip_depth == 0:
                    self._skip_tag = None
            return
        if tag == self._current:
            self._flush()

    def handle_data(self, data):
        if self._skip_depth or self._current is None:
            return
        self._buffer.append(data)

    def close(self):  # noqa: D102
        super().close()
        self._flush()


def extract_blocks(html: str) -> list[Block]:
    parser = _BlockExtractor()
    parser.feed(html)
    parser.close()
    return [b for b in parser.blocks if b.text]


# Section markers that appear at the head of a paragraph in these editions,
# e.g. "4. Take away thy opinion" or "IV. Take away thy opinion".
_ARABIC_MARKER = re.compile(r"^(\d{1,3})\s*[.)·:]\s+(?=\S)")
_ROMAN_MARKER = re.compile(r"^([IVXLC]{1,7})\s*[.)·:]\s+(?=[A-Z\"'“])")


def split_leading_marker(text: str) -> tuple[str | None, str]:
    """Split an explicit leading section number from a paragraph.

    Returns (marker, remainder). `marker` is None when the paragraph carries no
    explicit number - which the callers treat as a signal that the text cannot
    be cited by that number, rather than guessing one.
    """
    match = _ARABIC_MARKER.match(text)
    if match:
        return match.group(1), text[match.end():].strip()
    match = _ROMAN_MARKER.match(text)
    if match:
        return match.group(1), text[match.end():].strip()
    return None, text
