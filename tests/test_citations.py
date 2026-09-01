from stoic import citations
from tests.fixtures import build_fixture_store


def allowed_from(store, ids):
    return {p.id: p for p in store.get_many(ids)}


def test_marker_extraction_and_stripping():
    text = "A claim [[meditations:4.7]] and another [[enchiridion:5]], repeated [[meditations:4.7]]."
    assert citations.extract_markers(text) == ["meditations:4.7", "enchiridion:5"]
    assert "[[" not in citations.strip_markers(text)


def test_accepts_a_grounded_answer():
    store = build_fixture_store()
    allowed = allowed_from(store, ["enchiridion:5"])
    result = citations.validate(
        "The disturbance is coming from the judgement you added [[enchiridion:5]].",
        allowed,
    )
    assert result.ok
    assert result.cited_ids == ["enchiridion:5"]


def test_rejects_a_fabricated_passage_id():
    store = build_fixture_store()
    allowed = allowed_from(store, ["enchiridion:5"])
    result = citations.validate(
        "Seneca addresses this directly [[letters:412]].", allowed, corpus_has=set()
    )
    assert not result.ok
    assert any(v.kind == "fabricated_citation" for v in result.violations)


def test_rejects_a_real_id_that_was_not_retrieved():
    store = build_fixture_store()
    allowed = allowed_from(store, ["enchiridion:5"])
    result = citations.validate(
        "See also [[letters:78]].", allowed, corpus_has={"letters:78"}
    )
    assert not result.ok
    assert any(v.kind == "uncontexted_citation" for v in result.violations)


def test_rejects_a_quotation_that_is_not_in_the_passage():
    store = build_fixture_store()
    allowed = allowed_from(store, ["enchiridion:5"])
    result = citations.validate(
        'Epictetus writes: "The chief task in life is to separate what is in our '
        'control from what is not." [[enchiridion:5]]',
        allowed,
    )
    assert not result.ok
    assert any(v.kind == "unverified_quotation" for v in result.violations)


def test_accepts_a_verbatim_quotation():
    store = build_fixture_store()
    allowed = allowed_from(store, ["enchiridion:5"])
    result = citations.validate(
        'The line runs: "People are disturbed not by events but by their opinions '
        'about events" [[enchiridion:5]].',
        allowed,
    )
    assert result.ok


def test_quotation_matching_survives_punctuation_and_case_differences():
    store = build_fixture_store()
    allowed = allowed_from(store, ["enchiridion:5"])
    result = citations.validate(
        'He puts it as “people are disturbed NOT by events — but by their opinions '
        'about events” [[enchiridion:5]].',
        allowed,
    )
    assert result.ok, [v.detail for v in result.violations]


def test_flags_a_long_uncited_paragraph_softly():
    store = build_fixture_store()
    allowed = allowed_from(store, ["enchiridion:5"])
    text = (
        "The Stoics held that virtue is the only genuine good and that health and "
        "wealth are preferred indifferents, which is why they thought no external "
        "circumstance could ever make a person truly worse off in the end.\n\n"
        "That much is grounded [[enchiridion:5]]."
    )
    result = citations.validate(text, allowed)
    assert result.ok  # soft only
    assert any(v.kind == "uncited_paragraph" for v in result.violations)


def test_questions_back_to_the_user_need_no_citation():
    store = build_fixture_store()
    allowed = allowed_from(store, ["enchiridion:5"])
    text = (
        "Grounded claim here [[enchiridion:5]].\n\n"
        "What exactly are you afraid will happen if you say nothing, and which part "
        "of that outcome is actually yours to decide rather than theirs to hand you?"
    )
    result = citations.validate(text, allowed)
    assert not any(v.kind == "uncited_paragraph" for v in result.violations)


def test_answer_with_no_citations_at_all_is_rejected():
    store = build_fixture_store()
    allowed = allowed_from(store, ["enchiridion:5"])
    text = " ".join(["The Stoic view is that you should simply endure this calmly."] * 6)
    result = citations.validate(text, allowed)
    assert not result.ok
    assert any(v.kind == "no_citations" for v in result.violations)


def test_render_numbers_markers_in_order_of_appearance():
    store = build_fixture_store()
    allowed = allowed_from(store, ["enchiridion:5", "meditations:4.7"])
    rendered = citations.render(
        "First point [[meditations:4.7]]. Second [[enchiridion:5]]. Back to first "
        "[[meditations:4.7]].",
        allowed,
    )
    assert "[1]" in rendered.text and "[2]" in rendered.text
    assert "[[" not in rendered.text
    assert [c["n"] for c in rendered.citations] == [1, 2]
    assert rendered.citations[0]["reference"] == "Meditations 4.7"
    assert rendered.citations[1]["reference"] == "Enchiridion 5"
    assert rendered.citations[0]["source_url"].startswith("https://")


def test_repair_instructions_name_every_problem():
    store = build_fixture_store()
    allowed = allowed_from(store, ["enchiridion:5"])
    result = citations.validate("Claim [[letters:999]].", allowed, corpus_has=set())
    instructions = result.repair_instructions()
    assert "letters:999" in instructions
    assert "SOURCES" in instructions
