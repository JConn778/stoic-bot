from stoic import citations
from tests.fixtures import build_fixture_store


def allowed_from(store, ids):
    return {p.id: p for p in store.get_many(ids)}


def test_marker_extraction_and_stripping():
    text = "A claim [[meditations:4.7]] and another [[discourses:1.25]], repeated [[meditations:4.7]]."
    assert citations.extract_markers(text) == ["meditations:4.7", "discourses:1.25"]
    assert "[[" not in citations.strip_markers(text)


def test_accepts_a_grounded_answer():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    result = citations.validate(
        "The disturbance is coming from the judgement you added [[discourses:1.25]].",
        allowed,
    )
    assert result.ok
    assert result.cited_ids == ["discourses:1.25"]


def test_rejects_a_fabricated_passage_id():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    result = citations.validate(
        "Seneca addresses this directly [[letters:412]].", allowed, corpus_has=set()
    )
    assert not result.ok
    assert any(v.kind == "fabricated_citation" for v in result.violations)


def test_rejects_a_real_id_that_was_not_retrieved():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    result = citations.validate(
        "See also [[meditations:2.1]].", allowed, corpus_has={"meditations:2.1"}
    )
    assert not result.ok
    assert any(v.kind == "uncontexted_citation" for v in result.violations)


def test_rejects_a_quotation_that_is_not_in_the_passage():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    result = citations.validate(
        'Epictetus writes: "The chief task in life is to separate what is in our '
        'control from what is not." [[discourses:1.25]]',
        allowed,
    )
    assert not result.ok
    assert any(v.kind == "unverified_quotation" for v in result.violations)


def test_accepts_a_verbatim_quotation():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    result = citations.validate(
        'The line runs: "People are disturbed not by events but by their opinions '
        'about events" [[discourses:1.25]].',
        allowed,
    )
    assert result.ok


def test_quotation_matching_survives_punctuation_and_case_differences():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    result = citations.validate(
        'He puts it as “people are disturbed NOT by events — but by their opinions '
        'about events” [[discourses:1.25]].',
        allowed,
    )
    assert result.ok, [v.detail for v in result.violations]


def test_an_uncited_doctrinal_claim_is_rejected_even_beside_a_cited_one():
    """Citing somewhere does not license claiming everywhere.

    This used to pass: the per-paragraph check was soft, so an answer that
    cited one passage could assert anything it liked in every other paragraph.
    """
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    text = (
        "The Stoics held that virtue is the only genuine good and that health and "
        "wealth are preferred indifferents, which is why they thought no external "
        "circumstance could ever make a person truly worse off in the end.\n\n"
        "That much is grounded [[discourses:1.25]]."
    )
    result = citations.validate(text, allowed)
    assert not result.ok
    assert any(v.kind == "uncited_claim" for v in result.violations)


def test_questions_back_to_the_user_need_no_citation():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    text = (
        "Grounded claim here [[discourses:1.25]].\n\n"
        "What exactly are you afraid will happen if you say nothing, and which part "
        "of that outcome is actually yours to decide rather than theirs to hand you?"
    )
    result = citations.validate(text, allowed)
    assert not any(v.kind == "uncited_paragraph" for v in result.violations)


def test_an_uncited_answer_that_only_asserts_doctrine_is_rejected():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    text = " ".join(["The Stoic view is that you should simply endure this calmly."] * 6)
    result = citations.validate(text, allowed)
    assert not result.ok
    assert any(v.kind == "uncited_claim" for v in result.violations)


def test_a_conversational_reply_needs_no_citation_at_all():
    """The defect this whole change exists for.

    Someone answered a challenge with three paragraphs about their own life and
    asked what the philosopher made of it. A reply that engages with THEM makes
    no claim about Stoic thought, so it cited nothing — and the old rule
    ("cited nothing and over 40 words") withheld it. A sincere answer earned a
    refusal. The rule the model is actually given has always said the citation
    requirement applies to claims about Stoic philosophy, not to conversation;
    this is the enforcement finally agreeing with it.
    """
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    text = (
        "What you are describing is not really about the cloak. It is about "
        "which people you are willing to be taught by, and you have already "
        "noticed that you sort them before they open their mouths.\n\n"
        "You said you would listen harder to the professor than to the man on "
        "the street saying the identical sentence. That is the part worth "
        "sitting with, and you got there yourself."
    )
    result = citations.validate(text, allowed)
    assert result.ok, [v.detail for v in result.violations]
    assert result.cited_ids == []


def test_conversation_is_not_a_route_around_the_guarantee():
    """Not requiring a citation is not the same as permitting invention."""
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    fabricated = citations.validate(
        "That is worth sitting with, and it is what he meant [[meditations:99.99]].",
        allowed,
    )
    assert not fabricated.ok

    misquoted = citations.validate(
        'You are right about that, and as he put it, "a sentence that appears '
        'in no surviving Stoic text whatsoever" [[discourses:1.25]].',
        allowed,
    )
    assert not misquoted.ok


def test_render_numbers_markers_in_order_of_appearance():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25", "meditations:4.7"])
    rendered = citations.render(
        "First point [[meditations:4.7]]. Second [[discourses:1.25]]. Back to first "
        "[[meditations:4.7]].",
        allowed,
    )
    assert "[1]" in rendered.text and "[2]" in rendered.text
    assert "[[" not in rendered.text
    assert [c["n"] for c in rendered.citations] == [1, 2]
    assert rendered.citations[0]["reference"] == "Meditations 4.7"
    assert rendered.citations[1]["reference"] == "Discourses 1.25"
    assert rendered.citations[0]["source_url"].startswith("https://")


def test_repair_instructions_name_every_problem():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    result = citations.validate("Claim [[letters:999]].", allowed, corpus_has=set())
    instructions = result.repair_instructions()
    assert "letters:999" in instructions
    assert "SOURCES" in instructions


# --------------------------------------------------------------- normalisation
# Smaller models get the reference right and the syntax wrong. Parsing loosely
# is safe only because validation stays strict; these tests pin that boundary.


def test_single_bracket_markers_are_normalised():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    text = "The judgement is yours [discourses:1.25]."
    assert citations.normalize_markers(text, allowed) == (
        "The judgement is yours [[discourses:1.25]]."
    )
    assert citations.validate(text, allowed).ok


def test_a_printed_label_is_mapped_back_to_its_id():
    store = build_fixture_store()
    allowed = allowed_from(store, ["meditations:4.7"])
    text = "Marcus makes the same move [[Meditations 4.7]]."
    assert "[[meditations:4.7]]" in citations.normalize_markers(text, allowed)


def test_spacing_and_capitalisation_are_tolerated():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    text = "A claim [[ Discourses : 1.25 ]]."
    assert "[[discourses:1.25]]" in citations.normalize_markers(text, allowed)


def test_normalisation_never_admits_a_passage_that_was_not_supplied():
    """The whole safety argument: loose parsing cannot become permission."""
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])

    # Real passage, real syntax, but not retrieved this turn.
    text = "Seneca covers it [meditations:2.1]."
    assert citations.normalize_markers(text, allowed) == text, "must not be rewritten"
    result = citations.validate(text, allowed, corpus_has={"meditations:2.1"})
    assert not result.ok

    # Wholly invented reference.
    invented = "Seneca covers it [letters:412]."
    assert citations.normalize_markers(invented, allowed) == invented
    assert not citations.validate(invented, allowed, corpus_has=set()).ok


def test_a_label_for_an_unsupplied_passage_is_left_alone():
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    text = "As Marcus says [[Meditations 4.7]]."
    assert citations.normalize_markers(text, allowed) == text


def test_rendered_output_is_not_re_normalised_into_citations():
    """[1] is the rendered form and must never be read back as a reference."""
    store = build_fixture_store()
    allowed = allowed_from(store, ["discourses:1.25"])
    text = "A claim [1] and another [2]."
    assert citations.normalize_markers(text, allowed) == text
