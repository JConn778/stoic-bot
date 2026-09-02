# Standing instructions for this project

Notes from the person this is built for. They outlive any one session, so they
live here rather than in a conversation that gets summarised away.

## Do not build or publish the phone build

No `scripts/build_artifact*.py`, no publishing to claude.ai. Asked for
directly, and for a good reason: two implementations of the same app drift, and
the drift lands on the person using it. It has already happened once - the
hosted page ran months-old prompts while the desktop app had current ones.

`artifact/page.html` stays in the repository, and edits that keep it honest -
reading generated data instead of a retyped copy - are fine to make in passing.
Building it and pushing it live is not.

The desktop app is the product. `make serve`.

## The guarantee

Never state Stoic teaching that is not traced to a passage in the corpus, and
never let that tracing be a promise made in a prompt. It is mechanical:
`stoic/citations.py` rejects a claim whose marker names a passage that was not
retrieved, or whose quotation is not verbatim in the passage it cites. An
answer that fails is withheld, not shown with a caveat.

## How it should read

Modern English, not archaic. A conversation, with someone on the other side of
it - not an examination, not a lecture, and not a quiz that grades the person's
answers. Disagreement is welcome; pleasant agreement is not why anyone came.

No streaks, badges, counters, or any other manufactured reason to return.

## Scope

One person uses this, locally. Collected data is not a concern - the journal
records by default and asks no permission.
