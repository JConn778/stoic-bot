# Stoic-bot

A tool for taking a situation apart with Stoic philosophy, where every claim about
what the Stoics thought is traced to a specific passage you can open and read.

The point is not that it cites things. The point is that the citations are
**checked**. Before any answer reaches you, every reference is verified against the
corpus and every quotation is matched against the source text word for word. An
answer that fails is sent back for correction, and if it fails again you are told
so rather than shown something unverifiable.

See [CHANGELOG.md](CHANGELOG.md) for what's changed and when — the version is
also shown in the app itself, in the web footer and `stoic corpus`.

## Why it works this way

A model asked to "only use real Stoic teachings" will still produce fluent,
plausible, subtly invented philosophy — a quotation that sounds like Seneca, a
citation to a letter that does not say that. Instructions alone cannot fix this,
because the failure is invisible in the output.

So the guarantee here is mechanical rather than promised:

| Layer | What it does |
|---|---|
| **Retrieval** (`stoic/retrieval.py`) | Picks the passages a turn may use. The model is shown these and nothing else. |
| **Backend** (`stoic/providers/`) | Whichever model answers — a free local one by default, Claude if configured. The guarantee does not depend on which. |
| **Generation** (`stoic/engine.py`) | Answers using only that material, citing by exact passage id. |
| **Verification** (`stoic/citations.py`) | Rejects any id that was not supplied, and any quotation whose words are not in the passage it is attributed to. |
| **Repair** | One correction round naming each specific failure; still failing means the answer is withheld. |

Because the model can only cite what retrieval handed it, a thin retrieval
degrades into *"the texts I can check do not address this"* — never into
invention. Answers are deliberately **not** streamed token-by-token: unverified
text is exactly what this project exists to avoid putting in front of you.

## Two ways to use it

**Counsel** — one voice working the problem with you, drawing on the whole corpus.

Both modes keep a rail of tappable openings above the composer for the whole
session — picking the next thread to pull is often the hardest part.

**The room** — the philosophers answer separately, then a short note on where
they converge and where they pull apart. Each may cite **only their own
surviving works**, and a voice appears only if the corpus gave it something to
say — so today that is Marcus Aurelius, Epictetus and Seneca. A philosopher
with nothing to cite stays silent rather than being handed someone else's
passage, which is what Seneca did until the *Dialogues* were added.

All of them speak in current, plain English. The Victorian register belongs to
the nineteenth-century translations, not to the people, and it gets in the way of
thinking with them.

### Today's challenge

If you have nothing to bring, the Stoics can put something to you instead.
**Today's challenge** poses one question drawn from a passage — an inventory of
where your attention actually went, a rehearsal of something not yet lost, an
audit of a commitment, a test of a word you lean on. It is the same for the
whole day and different tomorrow.

It does not accept a bland answer. If you reply with a mood where an action was
asked for, or a slogan where a reason was asked for, it names what is missing
and asks one sharper question.

Two limits keep that from becoming a nag:

- **It judges engagement, not virtue.** Whether you behaved well is not its
  business. Whether you answered the question is. A specific, honest answer is
  accepted even when it is short or unflattering — *"three hours on my phone and
  I told myself it was research"* is a complete answer.
- **It presses at most twice.** The cap is enforced in code, not left to the
  model. A challenge that cannot be satisfied is worth nothing.

An outright non-answer (*"I don't know"*) is pressed without calling the model
at all. That check is deliberately narrow: brevity is not evasion.

### It can end the conversation

Most chat tools are built to keep you talking — a question tacked onto every
answer, three more avenues you could explore. This one isn't. A turn can end on
a plain statement, and Stoic-bot will stop when stopping is the honest thing:

- **The work is done.** You have what you came for, so it finishes rather than
  inventing a next step.
- **The texts are exhausted and you're pressing anyway.** If you ask the same
  thing in new words, argue with what a passage plainly says, or look for a
  permission this material can't give, it says once what it can and cannot
  support — and leaves. Restating the same answer more gently to stay in the
  conversation would be a kind of dishonesty.
- **It has already told you the texts don't reach.** Hitting that wall twice
  ends it, instead of serving the same apology again.

Ending is deliberately reserved for exhaustion, not friction — disagreeing with
it, pushing back, or asking something hard is a conversation worth staying in.
When it does leave, the composer closes and one tap starts a new conversation.

## Setup

```bash
make install                 # dependencies
cp .env.example .env         # then pick a backend — see the top of the file
make setup                   # build the corpus and verify it (seconds)
make serve                   # http://127.0.0.1:8000
```

`make setup` builds the corpus and then **always** verifies it, including when the
build reported problems — which is exactly when you want the report. (Don't use
`make corpus && make verify`: the `&&` skips verification precisely in the failing
case. The separate targets still exist for re-running either half on its own.)

The build shallow-clones two public-domain editions from GitHub — Project
Gutenberg's Meditations and Standard Ebooks' Discourses — and parses them. It
touches no other host and **makes no calls to any model provider**: building the
corpus costs nothing, and a model is only used when you ask a question. The
clones are cached under `~/.cache/stoic-bot`, so re-runs need no network at all.
The corpus is written to `data/`, which is git-ignored — it is a build artifact,
not source, so a fresh checkout has to run this once.

Both editions were chosen for their *numbering*. Standard Ebooks' Meditations
carries George Long's text but prints no section numbers, and numbering it by
paragraph position puts 4.7 at 4.8 — which would make every citation in the work
quietly wrong while every structural check still passed.

### What verification checks

A build can succeed loudly and still leave something subtly wrong, so `verify`
tests the properties that matter rather than trusting a row count:

- **Search index** — that sampled passages are actually *reachable by search*, via
  a round trip through the index. This is the one that matters most: a passage
  present but unindexed is invisible, so the bot silently never cites it. Counting
  rows cannot detect this (`passages_fts` is an external-content table, so
  `COUNT(*)` reads the content table and always agrees with itself), and FTS5's
  own `integrity-check` does not catch it either.
- **Numbering gaps** — that each work's references run contiguously from 1, so a
  letter or a run of sections that failed to parse is reported (`missing entries
  63`, `book 4 missing 7-9`) rather than quietly absent.
- **Reference format** — that every locus has the shape its edition uses, so no
  citation is produced that would not resolve against the printed text.
- **Coverage, source links, passage text** — per-work counts, a resolvable URL on
  every passage, and nothing empty or truncated.

It exits non-zero if any check fails, naming the work and what was wrong.

### Signing off the corpus

Verification proves the corpus is *structurally* sound. It cannot prove that the
passage stored as `Meditations 4.7` is what Casaubon printed at 4.7 — a parser
that shifted every section by one would pass every structural check, and every
citation in that work would be wrong. Only a person comparing text to source can catch
that.

```bash
make sample          # a spread of passages, each beside the page it came from
```

`make sample` refuses to run against a corpus that was not built by
`make setup`, so fixture data can never be mistaken for the real thing.

Open a couple of the links and confirm the text sits at the reference shown.
Ten minutes, once. Record it in
[`docs/product-design/16-corpus-sign-off.md`](docs/product-design/16-corpus-sign-off.md).

### Choosing a model

Everything else here runs locally and needs no account. But something has to
read the passages and reason over them, so this is the one choice you have to
make. **Two of the three routes are free.** `.env.example` walks through all
three; the short version:

**1. A free hosted tier — nothing to install.** A free key from
[Google AI Studio](https://aistudio.google.com/apikey) and `gemini-2.5-flash`.
No card, no plan, no download, so it works on a machine that could not run a
model itself.

Not every free tier fits this app, and the reason is worth knowing before you
pick one. A turn here is large: the system prompt plus eight retrieved passages
is about **3,300 tokens**, and a council turn is about **7,900** across its
three calls. Several well-known free tiers cap tokens-per-minute below that —
Groq's allows 6,000 TPM, so a council turn cannot complete on it at all: one
philosopher answers and the rest throttle mid-turn. Google's allows 250,000.
[OpenRouter](https://openrouter.ai) also works and pools many free models, but
rate-limits harder per model.

The trade on any hosted free tier is that your text goes to that provider, and
on Google's it may be used to improve their products. This tool is for
describing real situations — work, grief, illness, money — so if that matters,
option 2 is the only one here with no such term.

**2. A model on your own machine — nothing leaves it.** Install
[Ollama](https://ollama.com), `ollama pull llama3.1:8b`, and run. No account, no
rate limit, and your situations stay on your disk. Costs a download and some
RAM: roughly `llama3.1:8b` at 8 GB, `qwen2.5:14b` at 16 GB, `qwen2.5:32b` above
that. Check [ollama.com/library](https://ollama.com/library) for current names.

**3. Claude — paid.** Set `STOIC_PROVIDER=anthropic` and supply
`ANTHROPIC_API_KEY` (or an `ant auth login` profile). Billed per token.

Routes 1 and 2 are the same code path: anything speaking the OpenAI
chat-completions dialect works by changing `STOIC_BASE_URL` and `STOIC_MODEL` —
OpenRouter, Ollama, LM Studio, llama.cpp's server. Nothing from a model vendor
is installed for either; the Anthropic SDK is an optional extra
(`pip install -e ".[anthropic]"`), pulled in by `make install` only so the test
suite can exercise both backends.

With no configuration at all, a present Anthropic key selects Claude and its
absence selects the OpenAI-compatible path. Whatever is chosen is named in the
UI footer and returned by `GET /api/corpus`, so it is never a mystery — and if
it cannot be reached, the error says which endpoint refused and what to change,
rather than reporting it as a failed citation check.

**Why a small model is enough here.** The usual reason not to trust one is that
it misremembers sources — which is exactly the job it is not doing. Retrieval
picks the passages and citation checking happens locally, so the model only has
to reason over text it was handed, and anything it invents is caught before you
see it. Local defaults account for the difference: fewer passages per turn to
fit smaller context windows, an extra repair round, council voices generated one
at a time, and lenient parsing of citation syntax (small models get the
reference right and the brackets wrong) with validation left strict.

The trade is quality of reasoning and speed, not trustworthiness. An 8B model
gives shorter, blunter, occasionally clumsier counsel; it does not give you a
citation that isn't real.

Council mode makes one call per speaking philosopher plus a synthesis, so a
single "room" turn is about four calls — free but slower locally, billed per
token on Anthropic.

### Speaking and listening

You can have it read its answers aloud, and answer it by speaking. Both run on
this machine.

**Reading aloud** needs nothing installed — it is your operating system's own
speech synthesis, the same thing that reads a PDF aloud in Preview. There is a
**Speak** toggle beside Ask. Only voices the browser reports as running locally
are used, so an answer is never sent anywhere to be spoken; if your machine has
none, the toggle is not offered rather than quietly falling back to a network
voice.

Citation numbers are not read out. An audiobook does not read footnotes aloud —
the numbers stay on screen where you can tap them. A *withheld* answer is
spoken, though: after a question, silence would read as a crash rather than as
the verifier doing its job.

The default macOS voices sound dated. The good ones are a free download under
**System Settings → Accessibility → Spoken Content → System Voice → Manage
Voices**, and the difference is not subtle.

**Being heard** needs a speech model, fetched once:

```bash
make whisper                  # base.en, about 150MB
make whisper WHISPER=small.en # better and slower
```

Then a microphone appears beside Ask. This is whisper.cpp running locally — the
browser's own speech recognition would have been a fraction of the code and
uploads your recording to Apple or Google, and what gets said to this program is
exactly what `.env.example` warns about: work, grief, illness, money. Hide it
again with `STOIC_LISTEN=off`.

The model is kept outside this folder, like the journal, so updating does not
delete it. Nothing is downloaded unless you run `make whisper`: a first
`make serve` will not silently pull hundreds of megabytes.

### Answers arrive as they are written

An answer is shown and spoken a paragraph at a time, as soon as each paragraph
has passed citation checking — rather than after the whole thing is finished,
which on a local model is ten or fifteen seconds of nothing.

This does not loosen the guarantee, and it is worth saying why. Every check made
is decided by the passages retrieved *before* the model started writing, so a
paragraph checked on its own gets exactly the verdict it would get inside the
whole answer. Nothing unverified is ever shown. If a later paragraph fails, the
verified ones stand and it stops there and says so; if the *first* one fails,
nothing has been shown yet, so it quietly regenerates the whole answer as it
always did.

### Looking back

What you brought and what came back is kept, so a practice is something you can
look at rather than only something you did.

```bash
stoic journal                 # the last ten entries
stoic journal --day 2026-09-02
stoic journal --export        # all of it, as JSON
stoic journal --forget-all    # asks first
```

**It is read back, not just written.** When you bring something it has heard
about before, what you said then goes into the prompt alongside the passages —
so a conversation resumed after three weeks is a conversation and not an
introduction. Matching is by theme rather than by wording: an evening you wrote
about losing your temper is found when you later ask about anger, though they
share barely a word.

Two limits on that, both deliberate. Your record is quotable but never citable —
nothing in it can become the basis of a claim about Stoic teaching, which still
needs a passage. And it is only raised when it genuinely bears; being told what
you said last month for no reason is unsettling rather than helpful.

The day's challenge uses it too: it steps over anything you worked through
recently, so the cycle does not come round to a question you have already
answered.

It lives at `~/.stoic-bot/journal.sqlite3` — **deliberately outside this
folder**, because the corpus is a build artefact that `make clean` deletes and
`make setup` rebuilds in a second, while the journal is the one thing here that
cannot be regenerated. Replacing the project folder to update it is normal;
anything kept inside would go with it.

Move it with `STOIC_JOURNAL_PATH`, or turn it off entirely with
`STOIC_JOURNAL=off`. Nothing is sent anywhere: it is a SQLite file on your disk,
and if it cannot be written the answer still arrives.

**Is the model you picked good enough?** Don't take anyone's word for it —
measure:

```bash
make check
```

This runs four real turns through questions the corpus answers well, and counts
how many passed citation verification. A model can be perfectly fluent and
still fail constantly at the one thing asked of it here: citing by exact id and
quoting verbatim. `check` tells you which you have, and distinguishes that from
a backend that simply is not reachable — different problems, different fixes.

There is also a terminal client:

```bash
stoic ask "my co-founder took credit for my work in front of the board"
stoic ask --council "I keep postponing a conversation I need to have"
stoic check
stoic corpus
```

## What is in the corpus

| Work | Author | Translation | Source | Cited as |
|---|---|---|---|---|
| *Meditations* | Marcus Aurelius | Meric Casaubon, 1634 | Project Gutenberg 2680 | `Meditations 4.7` |
| *Discourses* | Epictetus | George Long, 1877 | Standard Ebooks | `Discourses 1.1` |
| *Dialogues* — twelve works | Seneca | Aubrey Stewart, 1889 | Standard Ebooks | `On Anger 2.14` |

Seneca's twelve are catalogued separately because that is how each is cited:
*On Anger*, *On Benefits*, *On Clemency*, *On a Happy Life*, *On Leisure*, *On
Peace of Mind*, *On Providence*, *On the Firmness of the Wise Person*, *On the
Shortness of Life*, and the consolations *To Helvia*, *To Marcia* and *To
Polybius*. The three with books are cited book.chapter; the rest by chapter.

All public domain, cloned from git, all linking back to their source edition.
2,382 passages in total.

**A caveat on the Meditations, honestly stated.** Casaubon's sections are marked
by roman numerals in running prose, and the parser does not find all of them:
346 sections are recovered where a printed edition has roughly 490. A section it
misses is not lost — it is absorbed into the one before it, so *Meditations 6.22*
begins in the right place and runs on past where it should stop. Quotations from
it are still verbatim, and the reference still points into the right book, but a
line that belongs at 6.30 would be cited as 6.22. `stoic.ingest verify` now flags
any section long enough to suggest this, and the two that remain — 6.22 and 10.23
— are worth checking against a printed edition. The Discourses and the Dialogues
are unaffected: both carry their numbering in markup rather than in prose.

**Why these editions.** An edition is only usable here if it carries its own
canonical numbering. The Standard Ebooks *Meditations* has George Long's text —
the nicer translation — but no section numbers: its paragraphs do not map
one-to-one onto Long's sections, and numbering by position puts "Take away thy
opinion" at 4.8 when it is canonically 4.7. Every citation in the work would be
quietly wrong. Casaubon's 1634 text is more archaic but carries the numbering,
so it is the one that can be cited.



### What is deliberately absent

**Zeno, Cleanthes and Chrysippus.** Almost nothing they wrote survives. What we
have are secondhand summaries in later authors. Attributing a first-person opinion
to Chrysippus would be exactly the kind of confident fabrication this tool exists
to prevent, so the early Stoa is not represented as a voice.

**Musonius Rufus.** His lectures survive, but the standard English translation
(Lutz, 1947) has an unsettled copyright status, so no public-domain text can be
shipped with confidence.

**Epictetus' *Enchiridion* and Seneca's *Moral Letters*.** Both belong here and
both are public domain. No source edition has yet been found that carries their
numbering in a form this pipeline can verify, so they are absent rather than
guessed at.

Seneca does speak, though, through the *Dialogues* — which turn out to be the
better fit anyway. They are written to named people about particular troubles:
a friend's anger, a mother's grief, a life spent on the wrong things. Where
Marcus is writing privately to himself and Epictetus is teaching a room, Seneca
is answering somebody. That shows up in retrieval: ask about anger and *On
Anger* answers, ask about grief and the consolations do.

Adding a work means adding an entry to `stoic/catalog.py` and a parser branch — the
citation format, persona restrictions and verification all follow from that.

## Known limits

- **Retrieval is lexical** (SQLite FTS5/BM25 over a query widened by
  `stoic/lexicon.py`), not semantic. It is fast, offline, dependency-free and
  fully auditable — you can always see why a passage came back — but an unusual
  phrasing can miss a relevant passage. It will not invent one; it will say it
  found nothing.
- **The translations are old.** Casaubon (1634) and Long (1877) are faithful but
  dated, and
  occasionally a rendering reflects its own century. The link on every citation is
  there so you can judge for yourself. Opening a citation also offers **In plain
  English** — the same passage restated in current language, so "thou" and
  inverted clauses aren't standing between you and the idea. It is a reading
  aid, not a second citation: it restates what the passage says and stops
  there, never what it means for you or your situation — that reading is yours
  to do, same as with the passage itself. It can fail to appear (a slow or
  unreachable backend, or a draft that drifted from restating into advising and
  was withheld rather than shown) without anything else in the app being
  affected.
- **A verified citation is not an endorsement.** The tool guarantees the passage
  says what it is quoted as saying. Whether the passage is being applied well to
  your situation is your call.

## Layout

```
stoic/
  catalog.py      works, authors, canonical citation formats, source locations
  corpus/         SQLite + FTS5 storage and the Passage model
  ingest/         edition clones, per-work parsers, build/verify/sample CLI
  providers/      model backends: local (OpenAI-compatible) and Anthropic
  lexicon.py      everyday wording → the vocabulary of the translations
  retrieval.py    BM25 search, diversification, thin-retrieval detection
  citations.py    marker parsing, verification, rendering  ← the guarantee
  personas.py     the philosophers and their per-author work restrictions
  challenges.py   the daily challenge: forms, themes, non-answer detection
  cli.py          the `stoic` terminal client
  prompts.py      system prompts
  engine.py       orchestration: retrieve → generate → verify → repair
  server.py       FastAPI: SSE chat endpoint + passage lookup
web/              single-page UI, no build step
lantern/          the public showcase: example transcripts → verified static site
tests/            offline fixture corpus; no network or API key needed
```

## The showcase (`lantern/`)

A static page of example conversations, published on Lantern Bay. It is not a
second implementation of the app - it never calls a model - but a rendering of
real answers this engine gave:

```bash
python3 lantern/generate.py     # run lantern/scenarios.json through the engine (uses .env's model; journal forced off)
bash lantern/build.sh           # re-verify every saved answer with stoic/citations.py, then write lantern/site/
```

`build.sh` uses only the standard library and this package, and refuses to
build if any saved answer no longer passes the verifier - or, when a built
corpus is present, if the text under any citation has changed. CI rebuilds the
corpus and the site and fails if the committed `lantern/site/` is stale, so a
change to the verifier or the texts that breaks an example shows up at once:
regenerate that scenario and commit.

## Development

```bash
make test
```

Re-verify a corpus at any time with `make verify`, or inspect it with
`make stats`.

The test suite runs entirely offline against a synthetic fixture corpus, with no
API key and no model server — the
fixture text is invented, so no test can be mistaken for a claim about what a
Stoic actually wrote. It covers citation verification (including fabricated ids
and fabricated quotations), the parsers' refusal to invent section numbering,
persona isolation, and the HTTP layer.
