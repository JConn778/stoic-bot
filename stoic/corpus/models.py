"""The data model for a single citable passage."""

from __future__ import annotations

from dataclasses import dataclass

from stoic import catalog


@dataclass(frozen=True)
class Passage:
    """One citable unit of primary text.

    `locus` is the canonical reference within the work (e.g. "4.7" in the
    Meditations, "78" for a letter of Seneca). `part` is an artefact of
    chunking long units for retrieval: it is never presented as part of the
    citation, because "Discourses 1.1, part 2" is not a real reference.
    """

    id: str
    work_id: str
    author_id: str
    locus: str
    part: int
    text: str
    source_url: str

    @property
    def reference(self) -> str:
        return catalog.format_reference(self.work_id, self.locus)

    @property
    def author_name(self) -> str:
        return catalog.author(self.author_id).name

    @property
    def translator(self) -> str:
        return catalog.work(self.work_id).translator

    @property
    def translation_year(self) -> int:
        return catalog.work(self.work_id).translation_year

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "reference": self.reference,
            "author": self.author_name,
            "author_id": self.author_id,
            "work_id": self.work_id,
            "locus": self.locus,
            "text": self.text,
            "source_url": self.source_url,
            "translator": self.translator,
            "translation_year": self.translation_year,
        }


def make_passage_id(work_id: str, locus: str, part: int = 0) -> str:
    """Build the stable identifier the model cites and the validator checks."""
    base = f"{work_id}:{locus}"
    return base if part == 0 else f"{base}/{part}"
