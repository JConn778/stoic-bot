"""Which pieces of a half-written answer are safe to check and show."""

from __future__ import annotations

from stoic.streaming import ParagraphStream, quotes_balanced


def drain(deltas, *, finish=True):
    stream = ParagraphStream()
    out = []
    for delta in deltas:
        out.extend(stream.feed(delta))
    if finish:
        out.extend(stream.finish())
    return out


def test_a_paragraph_is_released_as_soon_as_it_is_complete():
    stream = ParagraphStream()
    assert stream.feed("The first thought.") == []      # no blank line yet
    assert stream.feed("\n\n") == ["The first thought."]
    assert stream.feed("The second.") == []
    assert stream.finish() == ["The second."]


def test_it_does_not_matter_where_the_deltas_fall():
    """Tokens arrive a few characters at a time and split anywhere."""
    whole = "One paragraph here.\n\nAnd a second one.\n\nA third."
    for size in (1, 3, 7, 40):
        pieces = [whole[i:i + size] for i in range(0, len(whole), size)]
        assert drain(pieces) == ["One paragraph here.", "And a second one.", "A third."]


def test_thinking_never_reaches_the_reader():
    """Reasoning models emit their scratchpad inline, and it must not be shown
    or checked - it is not part of the answer."""
    out = drain(["<think>I should ", "cite Discourses.</think>", "The answer.\n\n", "More."])
    assert out == ["The answer.", "More."]
    assert not any("think" in paragraph for paragraph in out)


def test_an_open_thought_holds_everything_after_it():
    """Until the block closes there is no way to know where the answer starts."""
    stream = ParagraphStream()
    assert stream.feed("<think>weighing it up\n\nstill weighing") == []
    assert stream.feed("</think>Here is the answer.\n\n") == ["Here is the answer."]


def test_a_quotation_spanning_a_blank_line_is_held_and_checked_whole():
    """The hole this closes: QUOTE_RE matches across newlines, so a quotation
    begun in one paragraph and closed in the next looks unclosed in both - and
    an unclosed quotation is not checked at all. Held together, it is."""
    out = drain(['He wrote "some words\n\n', 'and more words" there.\n\n', "Then this."])
    assert out == ['He wrote "some words\n\nand more words" there.', "Then this."]
    assert all(quotes_balanced(paragraph) for paragraph in out)


def test_a_quotation_left_open_at_the_end_is_still_released():
    """Held forever would mean silently dropping the end of an answer. It goes
    out at the close of the stream and is checked like anything else."""
    assert drain(['A start.\n\n', 'He said "and never closed it']) == [
        "A start.", 'He said "and never closed it'
    ]


def test_blank_runs_and_trailing_space_do_not_produce_empty_paragraphs():
    assert drain(["One.\n\n\n\n", "  \n\n", "Two.\n\n"]) == ["One.", "Two."]


def test_nothing_is_released_twice():
    stream = ParagraphStream()
    seen = []
    for delta in ["A.\n\n", "B.\n\n", "C"]:
        seen.extend(stream.feed(delta))
    seen.extend(stream.finish())
    assert seen == ["A.", "B.", "C"]
    assert stream.finish() == []


def test_the_whole_text_is_recoverable():
    stream = ParagraphStream()
    for delta in ["<think>x</think>One.\n\n", "Two."]:
        stream.feed(delta)
    stream.finish()
    assert stream.text == "One.\n\nTwo."


def test_quote_balance():
    assert quotes_balanced('nothing quoted')
    assert quotes_balanced('he said "this"')
    assert not quotes_balanced('he said "this')
    assert quotes_balanced("curly “quotes” count")
