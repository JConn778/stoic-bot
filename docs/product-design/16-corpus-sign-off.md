# Corpus Behaviour Sign-Off

Closes **GAP-004 / HR-4** — the only path in the system that has never run
end to end. Fill this in after building the corpus on a machine with normal
network access. Nobody else can do it: the build environment used for
development cannot reach en.wikisource.org.

---

## What you are signing off, and what you are not

`make verify` already checks, mechanically, that the corpus is **structurally**
sound: every reference numbered and contiguous, every passage linkable,
searchable and non-empty. That runs without you.

What it **cannot** check is whether the passage stored as `Meditations 4.7` is
what George Long actually printed at 4.7. A parser that silently shifted every
section by one would pass all thirteen structural checks. Only a person
comparing text to source can catch that — and if the numbering is off by even
one, **every citation in that work is wrong**, which defeats the entire point of
the product.

That comparison is the sign-off. It takes about ten minutes.

---

## Procedure

### 1. Build and verify
```bash
make setup
```
Expect roughly 145 read-only requests to en.wikisource.org, 2–5 minutes. Then
read the report. Passing looks like:

```
✓ coverage · Meditations                   ~500 passages
✓ coverage · The Discourses of Epictetus    ~95 passages
✓ coverage · The Encheiridion, or Manual    ~53 passages
✓ coverage · Moral Letters to Lucilius      124 passages
✓ search index          … sampled passages all reachable by search
✓ retrieval             5/5 sample themes return passages
✓ reference format      every reference matches its citation format
✓ numbering · …         1-N complete, no gaps
✓ source links          every passage links back to its source
✓ passage text          no empty or truncated passages
```

**If any check fails, stop here.** The build names the work to rebuild:
`python -m stoic.ingest build --only <work_id>`. A parser that could not
recover an edition's numbering fails loudly by design rather than guessing.

### 2. Spot-check the numbering — the part only you can do

`make sample` refuses to run against anything that was not built by
`make setup`. A real build records `source: en.wikisource.org`; test and demo
corpora do not, and their URLs carry a `/SYNTHETIC/` marker. If you see
**NOT A REAL CORPUS**, the passages are placeholders — comparing them to a
printed edition would show mismatches that mean nothing.
```bash
make sample
```
This prints a spread of passages, at least one per work, each with the source
URL it came from. For each: open the link, find the reference, and confirm the
text is there.

Check **at least one passage per work** — four total. Two per work is better.
You are checking the *numbering*, not the translation: Victorian phrasing that
reads oddly is expected and fine.

Use `make sample SEED=n` for a different set, or the same seed to reproduce one.

### 3. Record the result below

---

## Sign-off record

| Field | Value |
|---|---|
| Date | |
| Signed by | |
| Corpus built at (from `make verify`) | |
| Provenance line from `make verify` | ☐ `✓ provenance  built from en.wikisource.org` |
| `make verify` result | ☐ all 14 checks passed ☐ failures (list below) |
| Passages spot-checked | ___ across ___ works |
| Numbering correct in every checked passage | ☐ yes ☐ no |

**Per-work confirmation** (tick only what you actually opened):

- ☐ Meditations — reference checked: ______________
- ☐ Discourses — reference checked: ______________
- ☐ Enchiridion — reference checked: ______________
- ☐ Moral Letters — reference checked: ______________

**Notes / anything that looked wrong:**

```
```

---

## If something is wrong

**A reference is off.** Stop and report the work and the wrong reference. Do not
use the corpus. Every citation in that work is suspect, and the parser needs
fixing before the product is usable — this is precisely the failure the whole
project is built to prevent.

**A work is short or has gaps.** `make verify` names the missing entries
(`missing entries 63`, `book 4 missing 7-9`). Rebuild that work alone;
`data/cache/` makes it quick.

**The build could not reach Wikisource.** Check the network; the build refuses
to write a partial corpus silently and reports which work failed.

---

## What this unblocks

Once signed, GAP-004 closes and the readiness verdict in `13` loses its fourth
condition. It does **not** close HR-1 (screen-reader verification) or HR-2 (user
research) — those still need their own expertise.

One further step is worth doing after signing: re-run the browser QA matrix
against the real corpus. Long genuine passages are the likeliest source of a
layout defect the nine-passage fixture could not expose.
