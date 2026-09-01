# Stoic-bot

A tool for taking a situation apart with Stoic philosophy, where every claim about
what the Stoics thought is traced to a specific passage you can open and read.

The point is not that it cites things. The point is that the citations are
**checked**. Before any answer reaches you, every reference is verified against the
corpus and every quotation is matched against the source text word for word. An
answer that fails is sent back for correction, and if it fails again you are told
so rather than shown something unverifiable.

## Why it works this way

A model asked to "only use real Stoic teachings" will still produce fluent,
plausible, subtly invented philosophy — a quotation that sounds like Seneca, a
citation to a letter that does not say that. Instructions alone cannot fix this,
because the failure is invisible in the output.

So the guarantee here is mechanical rather than promised:

| Layer | What it does |
|---|---|
| **Retrieval** (`stoic/retrieval.py`) | Picks the passages a turn may use. The model is shown these and nothing else. |
| **Generation** (`stoic/engine.py`) | Answers using only that material, citing by exact passage id. |
| **Verification** (`stoic/citations.py`) | Rejects any id that was not supplied, and any quotation whose words are not in the passage it is attributed to. |
| **Repair** | One correction round naming each specific failure; still failing means the answer is withheld. |

Because the model can only cite what retrieval handed it, a thin retrieval
degrades into *"the texts I can check do not address this"* — never into
invention. Answers are deliberately **not** streamed token-by-token: unverified
text is exactly what this project exists to avoid putting in front of you.

## Two ways to use it

**Counsel** — one voice working the problem with you, drawing on all four works.

Both modes keep a rail of tappable openings above the composer for the whole
session — picking the next thread to pull is often the hardest part.

**The room** — Epictetus, Seneca and Marcus Aurelius each answer separately, then
a short note on where they converge and where they pull apart. Each philosopher
may cite **only their own surviving works**: Marcus never quotes Seneca. A voice
appears only if the corpus actually gave it something to say.

All of them speak in current, plain English. The Victorian register belongs to
the nineteenth-century translations, not to the people, and it gets in the way of
thinking with them.

## Setup

```bash
make install                 # dependencies
cp .env.example .env         # then add your ANTHROPIC_API_KEY
make corpus                  # downloads and parses the source texts (~5 min)
make verify                  # confirms every passage is numbered and linkable
make serve                   # http://127.0.0.1:8000
```

`make corpus` needs outbound access to `en.wikisource.org`. It caches pages under
`data/cache/`, so re-runs are cheap and `--offline` works afterwards. **Check the
build output the first time** — it reports passage counts per work, and refuses to
continue rather than guess if an upstream page layout has changed.

### Model and credentials

Answers come from **Claude Opus 5** (`claude-opus-5`). The running model is named
in the footer of the UI and returned by `GET /api/corpus`, so you can always see
what answered. To change it, set `STOIC_MODEL` in `.env`.

Credentials resolve through the Anthropic SDK's normal chain, so either works:

```bash
ANTHROPIC_API_KEY=sk-ant-...   # in .env
ant auth login                  # or an OAuth profile, no env var needed
```

Council mode makes one call per speaking philosopher plus a synthesis, so a
single "room" turn costs roughly four calls.

There is also a terminal client:

```bash
stoic ask "my co-founder took credit for my work in front of the board"
stoic ask --council "I keep postponing a conversation I need to have"
stoic corpus
```

## What is in the corpus

| Work | Author | Translation | Cited as |
|---|---|---|---|
| *Meditations* | Marcus Aurelius | George Long, 1862 | `Meditations 4.7` |
| *Discourses* | Epictetus | George Long, 1877 | `Discourses 1.1` |
| *Enchiridion* | Epictetus | George Long, 1877 | `Enchiridion 5` |
| *Moral Letters to Lucilius* | Seneca | Richard Mott Gummere, 1917 | `Letters 78` |

All public domain, all fetched from Wikisource, all linking back to the page they
came from.

### What is deliberately absent

**Zeno, Cleanthes and Chrysippus.** Almost nothing they wrote survives. What we
have are secondhand summaries in later authors. Attributing a first-person opinion
to Chrysippus would be exactly the kind of confident fabrication this tool exists
to prevent, so the early Stoa is not represented as a voice.

**Musonius Rufus.** His lectures survive, but the standard English translation
(Lutz, 1947) has an unsettled copyright status, so no public-domain text can be
shipped with confidence.

Adding a work means adding an entry to `stoic/catalog.py` and a parser branch — the
citation format, persona restrictions and verification all follow from that.

## Known limits

- **Retrieval is lexical** (SQLite FTS5/BM25 over a query widened by
  `stoic/lexicon.py`), not semantic. It is fast, offline, dependency-free and
  fully auditable — you can always see why a passage came back — but an unusual
  phrasing can miss a relevant passage. It will not invent one; it will say it
  found nothing.
- **The translations are Victorian.** Long and Gummere are faithful but dated, and
  occasionally a rendering reflects its own century. The link on every citation is
  there so you can judge for yourself.
- **A verified citation is not an endorsement.** The tool guarantees the passage
  says what it is quoted as saying. Whether the passage is being applied well to
  your situation is your call.

## Layout

```
stoic/
  catalog.py      works, authors, canonical citation formats, source locations
  corpus/         SQLite + FTS5 storage and the Passage model
  ingest/         Wikisource client, HTML→blocks, per-work parsers, build CLI
  lexicon.py      everyday wording → the vocabulary of the translations
  retrieval.py    BM25 search, diversification, thin-retrieval detection
  citations.py    marker parsing, verification, rendering  ← the guarantee
  personas.py     the philosophers and their per-author work restrictions
  prompts.py      system prompts
  engine.py       orchestration: retrieve → generate → verify → repair
  server.py       FastAPI: SSE chat endpoint + passage lookup
web/              single-page UI, no build step
tests/            offline fixture corpus; no network or API key needed
```

## Development

```bash
make test
```

The test suite runs entirely offline against a synthetic fixture corpus — the
fixture text is invented, so no test can be mistaken for a claim about what a
Stoic actually wrote. It covers citation verification (including fabricated ids
and fabricated quotations), the parsers' refusal to invent section numbering,
persona isolation, and the HTTP layer.
