"""Run the showcase scenarios through the real engine and save what it said.

    python3 lantern/generate.py                 # every scenario
    python3 lantern/generate.py credit-taken    # just one (or several)

This is the only step that calls a model, and it is never run by
`lantern/build.sh` or by Lantern Bay. It uses whatever backend `.env` names -
the free local model by default - and the same `StoicEngine.counsel` and
`StoicEngine.council` the app itself serves, so every example on the site is a
real answer that passed `stoic.citations.validate` at the moment it was given.

The journal is forced off: the examples are invented situations, and nothing
from anyone's own journal may be recalled into them.

A scenario whose answer was withheld is retried (up to --attempts) rather than
saved, because the showcase is meant to show the app working. Withholding is
still the right behaviour; it just isn't an example worth publishing.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

# Before anything reads settings: no journal, and no recall from one.
os.environ["STOIC_JOURNAL"] = "off"

from stoic import __version__  # noqa: E402
from stoic.config import load_settings  # noqa: E402
from stoic.corpus import CorpusStore  # noqa: E402
from stoic.engine import Answer, StoicEngine, Turn  # noqa: E402

SCENARIOS = HERE / "scenarios.json"
EXAMPLES = HERE / "examples"


def _answer(a: Answer) -> dict:
    d = a.as_dict()
    # Keep only what the page shows and the build re-checks.
    return {
        "speaker": d["speaker"],
        "speaker_id": d["speaker_id"],
        "text": d["text"],
        "grounded": d["grounded"],
        "closed": d["closed"],
        "citations": [
            {
                "n": c["n"],
                "id": c["id"],
                "work_id": c["work_id"],
                "author_id": c["author_id"],
                "locus": c["locus"],
                "text": c["text"],
                "source_url": c["source_url"],
            }
            for c in d["citations"]
        ],
    }


def run_scenario(engine: StoicEngine, scenario: dict) -> dict | None:
    history: list[Turn] = []
    turns = []
    for said in scenario["turns"]:
        print(f"  > {said[:70]}…", flush=True)
        if scenario["mode"] == "room":
            result = engine.council(said, history)
            replies = list(result.voices)
            if result.synthesis:
                replies.append(result.synthesis)
            # The same shape the web client sends back as history.
            spoken = "\n\n".join(f"{a.speaker}: {a.text}" for a in replies if a.grounded)
        else:
            answer = engine.counsel(said, history)
            replies = [answer]
            spoken = answer.text if answer.grounded else ""
        if not any(a.grounded and a.citations for a in replies):
            print("    no grounded, cited answer this time", flush=True)
            return None
        if any(not a.grounded for a in replies):
            print("    one reply was withheld", flush=True)
            return None
        turns.append({"user": said, "replies": [_answer(a) for a in replies]})
        history += [Turn("user", said), Turn("assistant", spoken)]
    return turns


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("slugs", nargs="*", help="only these scenarios")
    parser.add_argument("--attempts", type=int, default=3)
    args = parser.parse_args(argv)

    settings = load_settings()
    store = CorpusStore.open(settings.corpus_path)
    engine = StoicEngine(store, settings)
    scenarios = json.loads(SCENARIOS.read_text(encoding="utf-8"))["scenarios"]
    if args.slugs:
        scenarios = [s for s in scenarios if s["slug"] in args.slugs]
    EXAMPLES.mkdir(exist_ok=True)

    failed = []
    for scenario in scenarios:
        print(f"{scenario['slug']} ({scenario['mode']})", flush=True)
        for attempt in range(1, args.attempts + 1):
            turns = run_scenario(engine, scenario)
            if turns:
                break
            print(f"  attempt {attempt} failed", flush=True)
        if not turns:
            failed.append(scenario["slug"])
            continue
        record = {
            "slug": scenario["slug"],
            "title": scenario["title"],
            "mode": scenario["mode"],
            "generated": {
                "date": _dt.date.today().isoformat(),
                "app_version": __version__,
                "backend": settings.provider,
                "model": settings.model,
            },
            "turns": turns,
        }
        out = EXAMPLES / f"{scenario['slug']}.json"
        out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  wrote {out.relative_to(ROOT)}", flush=True)

    if failed:
        print(f"no publishable answer for: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
