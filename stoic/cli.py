"""Terminal client:  stoic ask "..." [--council]   |   stoic corpus"""

from __future__ import annotations

import argparse
import sys
import textwrap

from stoic import __version__, catalog
from stoic.config import load_settings
from stoic.corpus import CorpusStore, CorpusUnavailable
from stoic.engine import Answer, StoicEngine
from stoic.journal import Journal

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


# Questions that retrieval answers well from this corpus, so a failure here is
# the model's, not a thin-retrieval artefact. They span both works and all four
# of the themes the lexicon widens toward.
PROBES = [
    "My co-founder took credit for my work in front of the board.",
    "I keep postponing a conversation I need to have.",
    "Someone I love is ill and there is nothing I can do about it.",
    "What does it actually mean to say something is not up to me?",
]


def cmd_check(args: argparse.Namespace) -> int:
    """Measure whether the configured model is good enough for this job.

    The model's task here is narrow and unusually demanding in one specific
    way: it must cite passages by exact id and quote them verbatim, and the
    verifier rejects it when it does not. A model can be perfectly fluent and
    still fail that constantly. This runs real turns and counts.
    """
    import time

    settings = load_settings()
    try:
        store = CorpusStore.open(settings.corpus_path)
    except CorpusUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    try:
        engine = StoicEngine(store, settings)
    except Exception as exc:  # noqa: BLE001 - actionable setup message
        print(f"error: could not set up the model backend: {exc}", file=sys.stderr)
        return 1

    print(f"Backend: \033[1m{settings.backend_label}\033[0m")
    print(f"Probing with {len(PROBES)} questions the corpus answers well.\n")

    verified = backend_failed = 0
    for question in PROBES:
        label = question if len(question) <= 46 else question[:44] + "…"
        print(f"  … {label:<46}", end="", flush=True)
        started = time.monotonic()
        answer = engine.counsel(question)
        took = time.monotonic() - started

        if answer.withheld_reason == "backend":
            backend_failed += 1
            print(f"\r  \033[31m✗\033[0m {label:<46} could not reach the model")
            print(f"      \033[2m{answer.text.strip()[:180]}\033[0m")
            break
        if answer.grounded:
            verified += 1
            print(
                f"\r  \033[32m✓\033[0m {label:<46} "
                f"{len(answer.citations)} citations  {took:5.1f}s"
            )
        else:
            print(f"\r  \033[33m✗\033[0m {label:<46} failed verification  {took:5.1f}s")

    if backend_failed:
        print("\nThe backend could not be reached, so the model was never tested.")
        print("Fix the connection above, then run `stoic check` again.")
        return 1

    total = len(PROBES)
    print(f"\n\033[1m{verified}/{total}\033[0m answers passed citation verification.")
    if verified == total:
        print("This model is doing the job. Nothing further needed.")
    elif verified >= total - 1:
        print(
            "Usable. An occasional withheld answer is the system working as "
            "designed — but if it becomes common, try a stronger model."
        )
    elif verified:
        print(
            "Weak. It answers, but often cannot cite within the rules, so you "
            "will see 'withheld' a lot. Try a larger model, or raise "
            "STOIC_REPAIR_ATTEMPTS."
        )
    else:
        print(
            "Not usable for this. Every answer failed citation checking — the "
            "model is not following the citation format at all. Try a larger "
            "model before changing anything else."
        )
    return 0 if verified else 1


def _open_journal():
    settings = load_settings()
    if settings.journal_path is None:
        print(
            "Journalling is off (STOIC_JOURNAL=off). Remove that to start "
            "keeping a record.",
            file=sys.stderr,
        )
        return None
    journal = Journal.open(settings.journal_path)
    if journal is None:
        print(f"error: could not open {settings.journal_path}", file=sys.stderr)
    return journal


def cmd_journal(args: argparse.Namespace) -> int:
    """Look back at what was asked and answered."""
    journal = _open_journal()
    if journal is None:
        return 1

    if args.export:
        print(journal.export())
        return 0

    if args.forget_all:
        # Irreversible, so it asks — the only prompt in the program.
        print(f"This deletes all {journal.count()} entries from {journal.path}.")
        if input("Type 'delete' to confirm: ").strip() != "delete":
            print("Left alone.")
            return 1
        print(f"Deleted {journal.forget_all()} entries.")
        return 0

    if journal.count() == 0:
        print(f"Nothing recorded yet.  ({journal.path})")
        print("Answer a challenge or ask a question and it will be kept here.")
        return 0

    entries = journal.on_day(args.day) if args.day else journal.recent(args.count)
    if not entries:
        print(f"Nothing recorded on {args.day}.")
        return 0

    print(f"\033[2m{journal.path}  ({journal.count()} entries)\033[0m\n")
    for e in reversed(entries) if not args.day else entries:
        head = f"{e.day}  {e.kind}"
        if e.theme:
            head += f" · {e.theme}"
        print(f"\033[1m{head}\033[0m")
        if e.asked:
            print(textwrap.fill(e.asked, WRAP, initial_indent="  ", subsequent_indent="  "))
        if e.said:
            print("\n  \033[2myou said\033[0m")
            print(textwrap.fill(e.said, WRAP, initial_indent="  ", subsequent_indent="  "))
        if e.reply:
            label = e.speaker or "reply"
            print(f"\n  \033[2m{label}\033[0m")
            print(textwrap.fill(e.reply, WRAP, initial_indent="  ", subsequent_indent="  "))
        if e.citations:
            refs = ", ".join(c.get("reference", "") for c in e.citations)
            print(f"\n  \033[2m{refs}\033[0m")
        print()
    return 0


def cmd_corpus(args: argparse.Namespace) -> int:
    settings = load_settings()
    try:
        store = CorpusStore.open(settings.corpus_path)
    except CorpusUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Stoic-bot {__version__}")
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

    check = sub.add_parser(
        "check", help="test whether the configured model can cite within the rules"
    )
    check.set_defaults(func=cmd_check)

    journal = sub.add_parser("journal", help="look back at what you have worked through")
    journal.add_argument("--count", type=int, default=10, help="how many recent entries")
    journal.add_argument("--day", help="a single day, as YYYY-MM-DD")
    journal.add_argument("--export", action="store_true", help="print the whole journal as JSON")
    journal.add_argument(
        "--forget-all", action="store_true", help="delete everything (asks first)"
    )
    journal.set_defaults(func=cmd_journal)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
