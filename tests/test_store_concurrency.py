"""The corpus store is read from several threads at once.

Council mode generates each philosopher's answer on its own thread, and every
one of them searches the corpus and looks passages up. Sharing a single sqlite3
connection across those threads raises "bad parameter or other API misuse"
under load — intermittently, which is the worst way for it to fail. These tests
hammer the store hard enough to make that deterministic.
"""

import concurrent.futures

from stoic import retrieval
from tests.fixtures import ALL_FIXTURE_PASSAGES, build_fixture_store

THREADS = 12
ROUNDS = 40


def _run(work):
    with concurrent.futures.ThreadPoolExecutor(max_workers=THREADS) as pool:
        futures = [pool.submit(work, i) for i in range(THREADS * ROUNDS)]
        # .result() re-raises anything a worker hit.
        return [f.result() for f in concurrent.futures.as_completed(futures)]


def test_concurrent_lookups_do_not_corrupt_the_connection():
    store = build_fixture_store()
    ids = ["discourses:1.25", "meditations:4.7", "meditations:6.13", "discourses:1.1/1"]

    def work(i):
        return len(store.get_many(ids))

    assert set(_run(work)) == {len(ids)}


def test_concurrent_searches_do_not_corrupt_the_connection():
    store = build_fixture_store()
    queries = ["anger insult", "time shortness life", "power control will", "wealth"]

    def work(i):
        return retrieval.retrieve(store, queries[i % len(queries)], limit=5)

    assert all(r.hits for r in _run(work))


def test_mixed_reads_from_many_threads_stay_consistent():
    """Search, lookup, context and stats interleaved, as a council turn does."""
    store = build_fixture_store()

    def work(i):
        kind = i % 4
        if kind == 0:
            return len(retrieval.retrieve(store, "anger insult", limit=3).hits) > 0
        if kind == 1:
            return store.get("discourses:1.25") is not None
        if kind == 2:
            return len(store.locus_passages("discourses", "1.1")) == 2
        return store.count() == len(ALL_FIXTURE_PASSAGES)

    assert all(_run(work))
