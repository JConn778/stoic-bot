"""An offline fixture corpus.

The text here is deliberately synthetic — invented sentences that merely carry
the right vocabulary — so that no test can be mistaken for a claim about what a
Stoic actually wrote. Tests exercise mechanism; the real text arrives only
through `make corpus`.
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
        "enchiridion", "epictetus", "1", 0,
        "FIXTURE TEXT. Of things, some are within our own power and some are not; "
        "opinion and choice are ours, while reputation and the body are not ours.",
    ),
    (
        "enchiridion", "epictetus", "5", 0,
        "FIXTURE TEXT. People are disturbed not by events but by their opinions "
        "about events; the disturbance is added by the person, not by the thing.",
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
        "letters", "seneca", "1", 0,
        "FIXTURE TEXT. On time: gather and guard the hours, for while we postpone "
        "living, life is spent and wealth cannot buy an hour back.",
    ),
    (
        "letters", "seneca", "78", 0,
        "FIXTURE TEXT. On pain and sickness of the body, and on bearing what cannot "
        "be avoided without adding grief to it.",
    ),
]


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
        for work_id, author_id, locus, part, text in FIXTURE_PASSAGES
    ]
    store.add_passages(passages)
    store.finalize()
    return store
