from stoic import lexicon, retrieval
from stoic.corpus.store import SearchHit, build_match_query
from tests.fixtures import build_fixture_store


def test_lexicon_widens_everyday_wording_toward_the_editions():
    terms = lexicon.expand("my manager humiliated me in front of everyone")
    assert "reputation" in terms and "shame" in terms
    # The user's own words survive alongside the expansion.
    assert "manager" in terms


def test_lexicon_leaves_unrelated_queries_alone():
    terms = lexicon.expand("which kubernetes ingress controller should I pick")
    assert "reputation" not in terms
    assert set(terms) <= {"kubernetes", "ingress", "controller", "pick"}


def test_match_query_is_injection_safe():
    query = build_match_query(['anger" OR passages_fts MATCH "x', "NEAR"])
    assert query.count('"') % 2 == 0
    store = build_fixture_store()
    # Must not raise, and must not smuggle in operator syntax.
    store.search(['anger" OR "x', "AND", "*"])


def test_retrieval_finds_the_thematically_right_passage():
    store = build_fixture_store()
    found = retrieval.retrieve(store, "someone insulted me and I am furious")
    assert found.hits
    assert "discourses:1.1/1" in found.ids


def test_retrieval_can_be_restricted_to_one_philosophers_works():
    store = build_fixture_store()
    found = retrieval.retrieve(store, "time is slipping away from me", work_ids=["meditations"])
    assert found.hits
    assert all(hit.passage.work_id == "meditations" for hit in found.hits)
    assert all(hit.passage.author_id == "marcus_aurelius" for hit in found.hits)


def test_unrelated_query_returns_nothing_or_is_marked_thin():
    store = build_fixture_store()
    found = retrieval.retrieve(store, "kubernetes ingress controller latency")
    assert not found.hits or found.is_thin(0.8)


def test_diversify_caps_how_much_one_locus_can_dominate():
    store = build_fixture_store()
    passages = store.get_many(["discourses:1.1/1", "discourses:1.1/2", "discourses:1.25"])
    hits = [SearchHit(passage=p, score=10 - i) for i, p in enumerate(passages)]
    kept = retrieval.diversify(hits, limit=3, max_per_locus=1, max_per_work=5)
    loci = [(h.passage.work_id, h.passage.locus) for h in kept[:2]]
    assert len(set(loci)) == 2, "a single chapter should not take both top slots"


def test_diversify_backfills_rather_than_returning_short():
    store = build_fixture_store()
    passages = store.get_many(["discourses:1.1/1", "discourses:1.1/2"])
    hits = [SearchHit(passage=p, score=10 - i) for i, p in enumerate(passages)]
    kept = retrieval.diversify(hits, limit=2, max_per_locus=1, max_per_work=5)
    assert len(kept) == 2


def test_sources_block_leads_with_the_citable_id():
    store = build_fixture_store()
    found = retrieval.retrieve(store, "anger and insult")
    block = retrieval.format_sources_block(found.hits)
    first_id = found.ids[0]
    assert block.startswith(f"[[{first_id}]]")
    assert "tr. " in block


def test_an_empty_work_restriction_matches_nothing():
    """A philosopher with no works in the corpus must not fall through to
    everyone else's passages — that would break council isolation."""
    store = build_fixture_store()
    assert store.search(["opinion"], work_ids=[]) == []
    assert store.search(["opinion"], work_ids=None), "None still means unrestricted"
    assert retrieval.retrieve(store, "opinion judgement", work_ids=[]).hits == []
