"""The passage corpus: storage, retrieval-facing queries, and its data model."""

from stoic.corpus.models import Passage
from stoic.corpus.store import CorpusStore, CorpusUnavailable

__all__ = ["Passage", "CorpusStore", "CorpusUnavailable"]
