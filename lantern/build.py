"""Render lantern/site/ from the committed example transcripts - after
re-verifying every one of them with the app's own citation checker.

    PYTHONPATH=. python3 lantern/build.py        (what lantern/build.sh runs)

Standard library plus the `stoic` package only, no network, no model. Nothing
on the page is retyped: answers come from lantern/examples/*.json (written by
lantern/generate.py from the real engine), passage references, authors and
translators from stoic.catalog, and the pass/fail verdict from
stoic.citations.validate - the same function that decides, inside the app,
whether an answer is shown at all.

The build fails, and writes nothing, if any example no longer verifies. That
covers three kinds of drift:

* the verifier got stricter, and an old answer no longer meets the rule;
* the catalogue no longer knows a work or passage an answer cites;
* the corpus text changed under a citation (checked whenever a built corpus
  is present - data/corpus.sqlite3, or STOIC_CORPUS_PATH - which it is on the
  owner's machine; Lantern Bay's build has none and checks the passage text
  the answer was verified against at the time).
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import sqlite3
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from stoic import __version__, catalog, citations  # noqa: E402
from stoic.corpus.models import Passage  # noqa: E402
from stoic.personas import PERSONAS  # noqa: E402

EXAMPLES = HERE / "examples"
SRC = HERE / "src"
SITE = HERE / "site"
SCENARIOS = HERE / "scenarios.json"
REPO_URL = "https://github.com/JConn778/stoic-bot"

NUM_RE = re.compile(r"\[(\d+)\]")
BULLET_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")


class BuildError(Exception):
    pass


# ------------------------------------------------------------------ loading


def _corpus_path() -> Path | None:
    path = Path(os.environ.get("STOIC_CORPUS_PATH", ROOT / "data" / "corpus.sqlite3"))
    return path if path.is_file() else None


def _corpus_texts(ids: set[str]) -> dict[str, str] | None:
    path = _corpus_path()
    if path is None or not ids:
        return None
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        marks = ",".join("?" * len(ids))
        rows = conn.execute(f"SELECT id, text FROM passages WHERE id IN ({marks})", sorted(ids))
        return dict(rows.fetchall())
    finally:
        conn.close()


def load_examples() -> list[dict]:
    order = [s["slug"] for s in json.loads(SCENARIOS.read_text("utf-8"))["scenarios"]]
    found = {p.stem: json.loads(p.read_text("utf-8")) for p in sorted(EXAMPLES.glob("*.json"))}
    if not found:
        raise BuildError("no transcripts in lantern/examples/ - run lantern/generate.py")
    ranked = [found.pop(s) for s in order if s in found]
    return ranked + [found[k] for k in sorted(found)]


# ------------------------------------------------------------- verification


def _passage(c: dict) -> Passage:
    try:
        catalog.work(c["work_id"])
        catalog.author(c["author_id"])
    except KeyError as exc:
        raise BuildError(f"cites {c['id']}, but the catalogue has no {exc}") from None
    return Passage(
        id=c["id"], work_id=c["work_id"], author_id=c["author_id"], locus=c["locus"],
        part=int(c["id"].split("/")[1]) if "/" in c["id"] else 0,
        text=c["text"], source_url=c["source_url"],
    )


def verify_reply(reply: dict, where: str, corpus: dict[str, str] | None) -> dict[str, Passage]:
    """Re-run the app's verifier on one saved reply. Returns its passages."""
    if not reply.get("grounded", False):
        raise BuildError(f"{where}: this reply was withheld by the app; it is not an example")
    by_n = {c["n"]: c for c in reply["citations"]}
    allowed = {c["id"]: _passage(c) for c in reply["citations"]}

    if corpus is not None:
        for pid, p in allowed.items():
            if pid not in corpus:
                raise BuildError(f"{where}: cites {pid}, which is no longer in the corpus")
            if corpus[pid] != p.text:
                raise BuildError(
                    f"{where}: the corpus text of {pid} has changed since this answer "
                    "was verified - regenerate it (python3 lantern/generate.py "
                    f"<slug>)"
                )

    used = {int(n) for n in NUM_RE.findall(reply["text"])}
    if used != set(by_n):
        raise BuildError(
            f"{where}: markers {sorted(used)} do not match citations {sorted(by_n)}"
        )
    # Put back the [[work:locus]] markers the renderer turned into [n], and
    # hand the answer to the same check the app ran before showing it.
    marked = NUM_RE.sub(lambda m: f"[[{by_n[int(m.group(1))]['id']}]]", reply["text"])
    result = citations.validate(marked, allowed, corpus_has=set(allowed))
    if not result.ok:
        problems = "\n    ".join(v.detail for v in result.hard_violations)
        raise BuildError(f"{where}: no longer verifies:\n    {problems}")
    return allowed


# -------------------------------------------------------------- highlighting


def _tokens(text: str) -> list[tuple[str, int, int]]:
    """Word tokens as stoic.textutil.normalize_for_match sees them, with the
    character span each one occupies in the original text."""
    out: list[tuple[str, int, int]] = []
    cur, start = [], None
    for i, ch in enumerate(text):
        norm = unicodedata.normalize("NFKD", ch).lower()
        norm = re.sub(r"[^a-z0-9]", "", norm)
        if norm:
            if start is None:
                start = i
            cur.append(norm)
        elif start is not None:
            out.append(("".join(cur), start, i))
            cur, start = [], None
    if start is not None:
        out.append(("".join(cur), start, len(text)))
    return out


def quote_spans(passage: str, quotes: list[str]) -> list[tuple[int, int]]:
    """Where in `passage` each verified quotation sits."""
    toks = _tokens(passage)
    words = [t[0] for t in toks]
    spans = []
    for q in quotes:
        needle = [t[0] for t in _tokens(q)]
        if not needle:
            continue
        for i in range(len(words) - len(needle) + 1):
            if words[i : i + len(needle)] == needle:
                spans.append((toks[i][1], toks[i + len(needle) - 1][2]))
                break
    spans.sort()
    merged: list[tuple[int, int]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(e, merged[-1][1]))
        else:
            merged.append((s, e))
    return merged


def passage_html(text: str, spans: list[tuple[int, int]]) -> str:
    out, pos = [], 0
    for s, e in spans:
        out.append(html.escape(text[pos:s]))
        out.append(f"<mark>{html.escape(text[s:e])}</mark>")
        pos = e
    out.append(html.escape(text[pos:]))
    return "".join("<p>" + p.strip().replace("\n", " ") + "</p>" for p in "".join(out).split("\n\n") if p.strip())


# ------------------------------------------------------------------ prose


def _inline(text: str, cite_href) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", text)
    return NUM_RE.sub(lambda m: cite_href(int(m.group(1))), text)


def prose_html(text: str, cite_href) -> str:
    blocks = []
    for para in re.split(r"\n\s*\n", text.strip()):
        lines = [ln for ln in para.splitlines() if ln.strip()]
        if lines and all(BULLET_RE.match(ln) for ln in lines):
            items = "".join(
                f"<li>{_inline(BULLET_RE.sub('', ln), cite_href)}</li>"
                for ln in lines
            )
            blocks.append(f"<ul>{items}</ul>")
        else:
            blocks.append(f"<p>{_inline(' '.join(ln.strip() for ln in lines), cite_href)}</p>")
    return "\n".join(blocks)


# ------------------------------------------------------------------ pages

E = html.escape


def page(title: str, body: str, *, depth: int = 0, description: str = "") -> str:
    up = "../" * depth
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(description)}">
<link rel="stylesheet" href="{up}style.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top">
  <a class="brand" href="{up}index.html"><img src="{up}logo.png" alt="Stoic-bot" width="113" height="24"></a>
  <nav aria-label="Site">
    <a class="bay" href="{up}../../">← Lantern Bay</a>
    <a href="{up}index.html#examples">Examples</a>
    <a href="{up}index.html#why">Why it checks</a>
    <a href="{up}run.html">Run it yourself</a>
  </nav>
</header>
<main id="main">
{body}
</main>
<footer class="foot">
  <p><a href="{up}../../">Back to Lantern Bay</a> · Built from <a href="{REPO_URL}">the stoic-bot repository</a> (v{E(__version__)}). Every example on this site was re-checked by the app's own citation verifier when the page was built.</p>
</footer>
<dialog id="passage" aria-labelledby="passage-ref">
  <div class="dlg">
    <div class="dlg-head">
      <div><h2 id="passage-ref"></h2><p class="dlg-meta"></p></div>
      <button type="button" class="dlg-close" aria-label="Close">×</button>
    </div>
    <div class="dlg-body"></div>
    <p class="dlg-foot"></p>
  </div>
</dialog>
<script src="{up}site.js"></script>
</body>
</html>
"""


def speaker_label(reply: dict, mode: str) -> tuple[str, str]:
    sid = reply["speaker_id"]
    if sid == "synthesis":
        return "Where they meet", "synthesis"
    if sid in PERSONAS:
        return PERSONAS[sid].name, sid
    return ("Counsel" if mode == "counsel" else reply["speaker"]), "counsel"


def render_reply(reply, allowed, mode, anchor) -> tuple[str, int]:
    quotes = citations._quoted_spans(reply["text"])

    def href(n: int) -> str:
        return f'<a class="cite" href="#{anchor}-{n}" data-cite="{anchor}-{n}" aria-label="Source {n}">{n}</a>'

    notes = []
    for c in sorted(reply["citations"], key=lambda c: c["n"]):
        p = allowed[c["id"]]
        spans = quote_spans(p.text, quotes)
        quoted = " quoted" if spans else ""
        notes.append(
            f'<li id="{anchor}-{c["n"]}" class="source{quoted}" data-ref="{E(p.reference)}" '
            f'data-meta="{E(p.author_name)} · tr. {E(p.translator)}, {p.translation_year}" '
            f'data-url="{E(p.source_url)}">'
            f'<span class="n">{c["n"]}</span> <span class="ref">{E(p.reference)}</span> '
            f'<span class="who">{E(p.author_name)}</span>'
            f'<details><summary>Read the passage</summary><div class="ptext">{passage_html(p.text, spans)}</div>'
            f'<p class="src"><a href="{E(p.source_url)}" rel="noopener">Source edition</a> · tr. {E(p.translator)}, {p.translation_year}</p></details>'
            f"</li>"
        )
    name, cls = speaker_label(reply, mode)
    return (
        f'<article class="reply {cls}">'
        f'<h3 class="speaker">{E(name)}</h3>'
        f'<div class="prose">{prose_html(reply["text"], href)}</div>'
        + (f'<ol class="sources" aria-label="Sources">{"".join(notes)}</ol>' if notes else "")
        + "</article>",
        len(notes),
    )


MODE_NAME = {"counsel": "Counsel", "room": "The room"}
MODE_BLURB = {
    "counsel": "One voice working the problem with you, drawing on the whole corpus.",
    "room": "Marcus Aurelius, Epictetus and Seneca answer separately, each citing only their own surviving works - then a short note on where they meet and where they part.",
}


def render_example(ex: dict, verified: list[list[dict]]) -> tuple[str, int]:
    parts, total = [], 0
    for ti, turn in enumerate(ex["turns"]):
        parts.append(f'<div class="you"><span class="who-you">You</span><p>{E(turn["user"])}</p></div>')
        for ri, reply in enumerate(turn["replies"]):
            block, n = render_reply(reply, verified[ti][ri], ex["mode"], f"t{ti + 1}r{ri + 1}")
            parts.append(block)
            total += n
    g = ex["generated"]
    model = g.get("model", "")
    body = f"""
<div class="wrap">
  <p class="crumbs"><a href="../index.html#examples">← All examples</a></p>
  <p class="mode-tag mode-{ex['mode']}">{MODE_NAME[ex['mode']]}</p>
  <h1>{E(ex['title'])}</h1>
  <p class="lede small">{E(MODE_BLURB[ex['mode']])} An invented situation; a real answer from the app.</p>
  <div class="convo">
  {''.join(parts)}
  </div>
  <aside class="stamp">
    <p><strong>✓ {total} citation{'s' if total != 1 else ''} re-verified at build.</strong> Each numbered source was retrieved for this turn, and every quotation in quotation marks appears word for word in the passage it cites - checked by <code>stoic/citations.py</code> when this page was generated, not taken on trust.</p>
    <p class="small">Generated {E(g['date'])} by stoic-bot v{E(g['app_version'])} on a {'local model' if g.get('backend') == 'local' else 'Claude model'}{f' ({E(model)})' if model else ''}. Tap a number to read the passage; highlighted words are the ones quoted. The check proves each source is genuine and each quotation exact - not that the reading of it is right. That part is yours to judge.</p>
  </aside>
  <p class="next"><a href="../run.html">Run it on your own situation →</a></p>
</div>"""
    return body, total


def index_html(examples: list[dict], counts: dict[str, int]) -> str:
    cards = []
    for ex in examples:
        first = ex["turns"][0]["user"]
        cards.append(
            f'<li><a class="card" href="examples/{ex["slug"]}.html">'
            f'<span class="mode-tag mode-{ex["mode"]}">{MODE_NAME[ex["mode"]]}</span>'
            f'<span class="card-title">{E(ex["title"])}</span>'
            f'<span class="card-q">“{E(first)}”</span>'
            f'<span class="card-foot">{counts[ex["slug"]]} source{"s" if counts[ex["slug"]] != 1 else ""} checked · {len(ex["turns"])} turn{"s" if len(ex["turns"]) != 1 else ""}</span>'
            f"</a></li>"
        )
    total = sum(counts.values())
    return f"""
<div class="wrap">
  <section class="hero">
    <h1>Stoic counsel you can check.</h1>
    <p class="lede">Bring a situation; get Marcus Aurelius, Epictetus and Seneca on it in plain modern English. Every claim about what they thought links to the passage it rests on, and every quotation is matched word for word against the source text before you see it. An answer that fails is withheld, not shown with a caveat.</p>
    <p class="hero-links"><a class="btn" href="#examples">Read the examples</a> <a class="btn ghost" href="run.html">Run it yourself</a></p>
  </section>

  <section id="examples" aria-labelledby="ex-h">
    <h2 id="ex-h">Example conversations</h2>
    <p class="small">Invented situations, answered by the app itself. {len(examples)} conversations, {total} citations - all re-verified when this page was built.</p>
    <ul class="cards">{''.join(cards)}</ul>
  </section>

  <section id="why" aria-labelledby="why-h" class="why">
    <h2 id="why-h">Why the citations are checked</h2>
    <p>Ask a language model to "only use real Stoic teaching" and it will still produce fluent, plausible philosophy that nobody wrote - a line that sounds like Seneca, a reference to a passage that says something else. Instructions can't fix that, because the failure is invisible in the output.</p>
    <p>So stoic-bot doesn't ask the model to be honest. It checks.</p>
    <ol class="steps">
      <li><strong>Retrieve.</strong> Search a corpus of {_corpus_blurb()} and pick the passages this turn may use. The model sees those and nothing else.</li>
      <li><strong>Answer.</strong> The model writes, citing passages by their exact id.</li>
      <li><strong>Verify.</strong> Code - not the model - rejects any citation to a passage it wasn't given, any quotation that isn't word for word in the passage it cites, and any claim about Stoic teaching with no citation at all.</li>
      <li><strong>Repair or withhold.</strong> A failing answer gets one correction round naming each failure. If it still fails, you're told the texts don't support an answer.</li>
    </ol>
    <p>Because of that, a weak retrieval turns into "the texts I can check don't address this" - never into invention. And the guarantee doesn't depend on which model answers: a free model running on your own computer gets the same checks as Claude.</p>
    <p><strong>What the checks don't prove.</strong> They prove the passage is real, was in front of the model, and says the quoted words. They can't prove the model read it well. A small model can cite a genuine line and draw the wrong lesson from it - which is why every number opens the passage itself, so you can judge the reading for yourself.</p>
    <p class="small">The examples here were run through that same verifier again when this site was built. If a future change to the app or its texts meant one of them no longer passed, the site would refuse to build rather than show it.</p>
  </section>
</div>"""


def _corpus_blurb() -> str:
    works = len(catalog.WORKS)
    return f"public-domain translations - {works} works by Marcus Aurelius, Epictetus and Seneca -"


def run_html() -> str:
    return f"""
<div class="wrap narrow">
  <h1>Run it yourself</h1>
  <p class="lede">Stoic-bot runs on your own computer. It's free by default: a local model answers, nothing leaves your machine, and the citation checking is the same whichever model you use.</p>

  <h2>What you need</h2>
  <ul>
    <li>Python 3.10 or newer, and git.</li>
    <li>A model. The default is a free one running locally through <a href="https://ollama.com">Ollama</a> (about a 5 GB download for <code>llama3.1:8b</code>). Claude works too if you have an API key - optional, and paid.</li>
  </ul>

  <h2>Set it up</h2>
<pre><code>git clone {REPO_URL}.git
cd stoic-bot
make install                  # Python dependencies
make setup                    # fetch the public-domain texts, build and verify the corpus
bash scripts/use-ollama.sh    # point it at a local model (free, private)
make serve                    # open http://127.0.0.1:8000</code></pre>
  <p>Building the corpus downloads two public-domain editions from GitHub once and makes no calls to any model. After that it runs offline.</p>

  <h2>Using Claude instead</h2>
  <p>Copy <code>.env.example</code> to <code>.env</code>, set <code>STOIC_PROVIDER=anthropic</code> and add your API key. Answers tend to be sharper; the checking is identical.</p>

  <h2>Check your model</h2>
<pre><code>make check     # runs four real turns and counts how many pass verification</code></pre>
  <p>Worth running whenever you change models. A small model that can't cite within the rules gets its answers withheld rather than shown - you'll see "the texts don't support an answer", never an invented quotation.</p>

  <h2>What's in it</h2>
  <ul>
    <li><strong>Counsel</strong> - one voice working your situation through with you.</li>
    <li><strong>The room</strong> - Marcus, Epictetus and Seneca answer separately from their own works, then a note on where they agree and differ.</li>
    <li><strong>Today's challenge</strong> - one question drawn from a passage, if you have nothing to bring.</li>
    <li>A local journal of your conversations, kept on your machine.</li>
  </ul>
  <p>Full details are in the <a href="{REPO_URL}#readme">README</a>.</p>
</div>"""


# ------------------------------------------------------------------- build


def build() -> int:
    examples = load_examples()
    all_ids = {c["id"] for ex in examples for t in ex["turns"] for r in t["replies"] for c in r["citations"]}
    corpus = _corpus_texts(all_ids)

    verified: dict[str, list[list[dict]]] = {}
    errors = []
    for ex in examples:
        per_turn = []
        for ti, turn in enumerate(ex["turns"]):
            row = []
            for ri, reply in enumerate(turn["replies"]):
                where = f"{ex['slug']} turn {ti + 1} ({reply['speaker']})"
                try:
                    row.append(verify_reply(reply, where, corpus))
                except BuildError as exc:
                    errors.append(str(exc))
                    row.append({})
            per_turn.append(row)
        verified[ex["slug"]] = per_turn
    if errors:
        print("lantern: examples failed verification - site NOT built:", file=sys.stderr)
        for e in errors:
            print(f"  ✗ {e}", file=sys.stderr)
        return 1

    # Render to a scratch directory, then swap it in, so a failure part-way
    # never leaves a half-written site behind.
    tmp = SITE.with_name("site.tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp / "examples").mkdir(parents=True)
    counts = {}
    for ex in examples:
        body, n = render_example(ex, verified[ex["slug"]])
        counts[ex["slug"]] = n
        (tmp / "examples" / f"{ex['slug']}.html").write_text(
            page(f"{ex['title']} · Stoic-bot", body, depth=1,
                 description=f"An example conversation with Stoic-bot: {ex['title']}."),
            "utf-8",
        )
    (tmp / "index.html").write_text(
        page("Stoic-bot · Stoic counsel you can check", index_html(examples, counts),
             description="Stoic counsel where every citation and quotation is mechanically verified against the source texts."),
        "utf-8",
    )
    (tmp / "run.html").write_text(
        page("Run it yourself · Stoic-bot", run_html(),
             description="Run stoic-bot on your own computer with a free local model."),
        "utf-8",
    )
    for asset in SRC.iterdir():
        shutil.copy2(asset, tmp / asset.name)
    shutil.copy2(ROOT / "web" / "logo.png", tmp / "logo.png")
    shutil.rmtree(SITE, ignore_errors=True)
    tmp.rename(SITE)

    total = sum(counts.values())
    corpus_note = "against the built corpus" if corpus is not None else "against each answer's retrieved passages (no local corpus)"
    print(f"lantern: {len(examples)} examples, {total} citations verified {corpus_note}; wrote lantern/site/")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(build())
    except BuildError as exc:
        print(f"lantern: {exc}", file=sys.stderr)
        raise SystemExit(1)
