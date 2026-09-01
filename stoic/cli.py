"""Terminal client:  stoic ask "..." [--council]   |   stoic corpus"""

from __future__ import annotations

import argparse
import sys
import textwrap

from stoic import catalog
from stoic.config import load_settings
from stoic.corpus import CorpusStore, CorpusUnavailable
from stoic.engine import Answer, StoicEngine

WRAP = 84


def _print_answer(answer: Answer, *, show_speaker: bool) -> None:
    if show_speaker:
        print(f"\n\033[1m{answer.speaker}\033[0m")
    print()
    for paragraph in answer.text.split("\n\n"):
        print(textwrap.fill(paragraph.strip(), WRAP))
        print()
    if answer.citations:
        print("\033[2m" + "─" * WRAP + "\033[0m")
        for citation in answer.citations:
            print(
                f"\033[2m[{citation['n']}] {citation['reference']} — "
                f"{citation['author']}, tr. {citation['translator']} "
                f"{citation['translation_year']}\n    {citation['source_url']}\033[0m"
            )
    if not answer.grounded:
        print("\n\033[33m(withheld: failed citation verification)\033[0m")


def cmd_ask(args: argparse.Namespace) -> int:
    settings = load_settings()
    try:
        store = CorpusStore.open(settings.corpus_path)
    except CorpusUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    try:
        engine = StoicEngine(store, settings)
    except Exception as exc:  # noqa: BLE001 - actionable setup message
        if settings.provider == "anthropic":
            print(
                f"error: no Anthropic credentials found ({exc}).\n"
                "Add ANTHROPIC_API_KEY to .env, run `ant auth login`, or set "
                "STOIC_PROVIDER=local to run a free model on this machine.",
                file=sys.stderr,
            )
        else:
            print(f"error: could not set up the model backend: {exc}", file=sys.stderr)
        return 1
    question = " ".join(args.question)

    if args.council:
        print("\033[2mConvening the room…\033[0m")
        result = engine.council(question, on_voice=lambda a: _print_answer(a, show_speaker=True))
        if result.synthesis:
            _print_answer(result.synthesis, show_speaker=True)
    else:
        print("\033[2mSearching the texts…\033[0m")
        _print_answer(engine.counsel(question), show_speaker=False)
    return 0


def cmd_corpus(args: argparse.Namespace) -> int:
    settings = load_settings()
    try:
        store = CorpusStore.open(settings.corpus_path)
    except CorpusUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"{settings.corpus_path}  (built {store.get_meta('built_at') or 'unknown'})\n")
    for work_id, count in sorted(store.stats().items()):
        work = catalog.work(work_id)
        print(
            f"  {work.title:<40} {count:>5} passages  "
            f"tr. {work.translator} {work.translation_year}"
        )
    print(f"\n  {'TOTAL':<40} {store.count():>5}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="stoic", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    ask = sub.add_parser("ask", help="put a question to the texts")
    ask.add_argument("question", nargs="+")
    ask.add_argument(
        "--council", action="store_true", help="hear each philosopher separately"
    )
    ask.set_defaults(func=cmd_ask)

    corpus = sub.add_parser("corpus", help="show what is in the corpus")
    corpus.set_defaults(func=cmd_corpus)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
