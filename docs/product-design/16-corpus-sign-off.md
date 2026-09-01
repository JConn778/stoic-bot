# Corpus Behaviour Sign-Off

Tracks **GAP-004 / HR-4** — originally "the only path in the system that has
never run end to end."

> **Status update, 2026-09-01.** Most of this document described a situation
> that no longer exists. The corpus build was blocked here because it fetched
> from `en.wikisource.org`, which this environment cannot reach; it now parses
> two public-domain editions cloned from GitHub, and **runs anywhere in about a
> second**. It has been built and verified: 1135 passages, all 10 checks
> passing. The procedure below has been corrected — the previous version told
> you to check four works, two of which are not in the corpus, and to look for
> a provenance line that can no longer appear.

---

## What is mechanically confirmed

`make verify` checks that the corpus is **structurally** sound: every reference
numbered and contiguous, every passage linkable, searchable and non-empty. It
runs without you, and it passes.

Beyond that, the specific fear this document was written about — *a parser that
silently shifted every section by one, passing every structural check while
making every citation in the work wrong* — has been tested directly:

- **Meditations.** Passages 4.1–4.10 were compared against the roman-numeral
  section markers Project Gutenberg's text prints for Book IV. Each sits at the
  number the source itself prints; `Meditations 4.7` is "Let opinion be taken
  away, and no man will think himself wronged."
- **Discourses.** The chapter number is read from the edition's own `<h3>`
  roman heading, never from position, and the parser raises `StructureError`
  rather than guessing if those headings are missing. A positional shift is not
  a failure mode this parser has. Chapter titles at 1.1–1.5 match the canonical
  ones.

## What still needs a person

Both checks above compare the corpus to **the edition it was built from**. They
prove the parser did not shift anything. They cannot prove the *edition's* own
numbering matches the scholarly canon — for that, someone has to compare
against an independent printed copy.

That residual risk is much smaller than the original one, and it is not
parser-shaped: if Gutenberg's Casaubon disagrees with a modern critical text
about where 4.7 falls, no amount of code will notice. Ten minutes with any other
edition of the *Meditations* closes it.

---

## Procedure

### 1. Build and verify

```bash
make setup
```

Shallow-clones two editions from GitHub and parses them — about a second, no
Wikisource, no API key, no cost. Passing looks like:

```
✓ provenance                               built from gutenberg.org+standardebooks.org
✓ coverage · Meditations                   492 passages
✓ coverage · The Discourses of Epictetus   643 passages
✓ search index                             27 sampled passages all reachable by search
✓ retrieval                                5/5 sample themes return passages
✓ reference format                         every reference matches its citation format
✓ numbering · The Discourses of Epictetus  1-4 complete, no gaps
✓ numbering · Meditations                  1-12 complete, no gaps
✓ source links                             every passage links back to its source
✓ passage text                             no empty or truncated passages
```

**If any check fails, stop here.** The build names what went wrong. A parser
that could not recover an edition's numbering fails loudly by design rather
than guessing. The build is all-or-nothing; there is no per-work rebuild, and
none is needed at this speed. Clones are cached in `~/.cache/stoic-bot`, so
re-runs need no network.

### 2. Spot-check against an independent edition — the part only you can do

```bash
make sample
```

`make sample` refuses to run against anything not built by `make setup`. A real
build records `source: gutenberg.org+standardebooks.org`; test and demo corpora
do not, and their URLs carry a `/SYNTHETIC/` or `/FIXTURE/` marker. If you see
**NOT A REAL CORPUS**, the passages are placeholders and comparing them to a
printed edition would show mismatches that mean nothing.

This prints a spread of passages, at least one per work, each with the source
URL it came from. The link goes back to the edition the corpus was built from —
which is why the check that matters is against a *different* edition: any print
or reputable online copy of the *Meditations* or the *Discourses*.

Check **at least one passage per work — two total.** You are checking the
*numbering*, not the translation: archaic phrasing that reads oddly is expected.
Casaubon's 1634 English is genuinely strange in places and that is not a defect.

Use `make sample SEED=n` for a different set, or the same seed to reproduce one.

---

## Sign-off record

| Field | Value |
|---|---|
| Date | |
| Signed by | |
| Corpus built at (from `make verify`) | |
| Provenance line | ☐ `✓ provenance  built from gutenberg.org+standardebooks.org` |
| `make verify` result | ☐ all 10 checks passed ☐ failures (list below) |
| Passages spot-checked | ___ across ___ works |
| Independent edition used | ______________ |
| Numbering correct in every checked passage | ☐ yes ☐ no |

**Per-work confirmation** (tick only what you actually opened):

- ☐ Meditations — reference checked: ______________
- ☐ Discourses — reference checked: ______________

*(Enchiridion and Moral Letters are not in the corpus. See "What is
deliberately absent" in the README.)*

**Notes / anything that looked wrong:**

```
```

---

## If something is wrong

**A reference is off.** Stop and report the work and the wrong reference. Do not
use the corpus. Every citation in that work is suspect — this is precisely the
failure the whole project exists to prevent.

**A work is short or has gaps.** `make verify` names the missing entries
(`missing entries 63`, `book 4 missing 7-9`). Rebuild with `make setup`; the
cached clones make it immediate.

**The clone failed.** The build needs `github.com` and refuses to write a
partial corpus silently — it reports which work failed and stops.

---

## What this unblocks

The mechanical half of GAP-004 is closed: the build runs, verifies, and its
numbering has been cross-checked against both source editions. What remains is
the independent-edition comparison above, which is quick but genuinely needs a
person.

It does **not** close HR-1 (screen-reader verification) or HR-2 (user research);
those still need their own expertise.

One further step is worth doing: re-run the browser QA matrix against the real
corpus. Long genuine passages — Casaubon's sentences run much longer than the
fixtures' — are the likeliest source of a layout defect the nine-passage fixture
could not expose.
