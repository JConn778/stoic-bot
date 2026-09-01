"""CLI:  python -m stoic.ingest {build|verify|stats}"""

from __future__ import annotations

import argparse
import random
import sys
import textwrap
from pathlib import Path

from stoic import catalog
from stoic.config import REPO_ROOT, load_settings
from stoic.corpus import CorpusStore, CorpusUnavailable
from stoic.ingest.build import build_corpus
from stoic.ingest.verify import check_provenance, run_checks

CACHE_DIR = REPO_ROOT / "data" / "cache"


def cmd_build(args: argparse.Namespace) -> int:
    settings = load_settings()
    corpus_path = Path(args.corpus or settings.corpus_path)
    print(f"Building corpus at {corpus_path}")
    print("Source: en.wikisource.org (public-domain translations)\n")

    reports = build_corpus(
        corpus_path,
        CACHE_DIR,
        only=args.only or None,
        offline=args.offline,
    )

    failed = [r for r in reports.values() if not r.ok]
    total = sum(r.passages for r in reports.values())
    print(f"\n{total} passages written to {corpus_path}")
    if failed:
        print(
            f"\n{len(failed)} work(s) had problems. The corpus was still written, "
            "but citations for those works may be incomplete.\n"
            "Re-run with --only <work_id> after checking the source pages."
        )
        return 1
    print("All works ingested cleanly.")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    settings = load_settings()
    corpus_path = Path(args.corpus or settings.corpus_path)
    try:
        store = CorpusStore.open(corpus_path)
    except CorpusUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"Corpus: {corpus_path}")
    print(f"Built:  {store.get_meta('built_at') or 'unknown'}\n")

    checks = run_checks(store)
    width = max(len(c.name) for c in checks)
    for check in checks:
        mark = "\u2713" if check.ok else "\u2717"
        print(f"  {mark} {check.name:<{width}}  {check.detail}")

    failed = [c for c in checks if not c.ok]
    print()
    if failed:
        print(
            f"{len(failed)} of {len(checks)} checks failed. The corpus is usable, but "
            "answers cannot cite what is missing."
        )
        print("Rerun `make setup` (cached pages make it quick), or rebuild one work")
        print("with `python -m stoic.ingest build --only <work_id>`.")
        return 1
    print(f"All {len(checks)} checks passed. {store.count()} passages, every one "
          "numbered, linkable and searchable.")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    settings = load_settings()
    corpus_path = Path(args.corpus or settings.corpus_path)
    try:
        store = CorpusStore.open(corpus_path)
    except CorpusUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    stats = store.stats()
    width = max((len(catalog.work(w).title) for w in stats), default=10)
    for work_id, count in sorted(stats.items()):
        work = catalog.work(work_id)
        author = catalog.author(work.author_id)
        print(
            f"{work.title:<{width}}  {count:>5} passages   "
            f"{author.name} · tr. {work.translator} ({work.translation_year})"
        )
    print(f"{'TOTAL':<{width}}  {store.count():>5} passages")
    return 0


def cmd_sample(args: argparse.Namespace) -> int:
    """Print passages beside their source URLs, for human spot-checking.

    `verify` proves the corpus is structurally sound: numbered, complete,
    linkable, searchable. It cannot prove that the passage stored as
    "Meditations 4.7" is what the translator actually printed at 4.7 — only a
    person comparing it to the source can establish that. This command makes
    that comparison quick by pulling a spread of passages and pairing each with
    the page it came from.
    """
    settings = load_settings()
    corpus_path = Path(args.corpus or settings.corpus_path)
    try:
        store = CorpusStore.open(corpus_path)
    except CorpusUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    # Refuse to present fixture data for sign-off. Checking placeholder text
    # against a real edition would certify nothing, and the mismatch would look
    # like a parser bug.
    provenance = check_provenance(store)
    if not provenance.ok:
        print("!" * 78)
        print("NOT A REAL CORPUS — DO NOT SIGN OFF ON THIS")
        print("!" * 78)
        print(f"\n  {provenance.detail}.\n")
        print("  These passages are placeholders. Comparing them to the printed")
        print("  editions will show mismatches that mean nothing.\n")
        print("  Build the real corpus first:  make setup\n")
        return 2

    rng = random.Random(args.seed)
    per_work = max(1, args.count // max(1, len(catalog.WORKS)))

    print("CORPUS SPOT CHECK")
    print(f"Corpus: {corpus_path}")
    print(f"Built:  {store.get_meta('built_at') or 'unknown'}")
    print(f"Seed:   {args.seed}  (rerun with --seed {args.seed} for the same sample)\n")
    print("For each passage below, open the source link and confirm the text")
    print("appears at the reference shown. You are checking the NUMBERING, not")
    print("the translation.\n")

    shown = 0
    for work_id in sorted(catalog.WORKS):
        work = catalog.work(work_id)
        rows = store.query(
            "SELECT id, locus, text, source_url FROM passages WHERE work_id = ? ORDER BY id",
            (work_id,),
        )
        if not rows:
            print(f"  ! {work.title}: no passages in the corpus\n")
            continue

        print("=" * 78)
        print(f"{work.title} — tr. {work.translator}, {work.translation_year}")
        print("=" * 78)
        for row in rng.sample(list(rows), min(per_work, len(rows))):
            shown += 1
            reference = catalog.format_reference(work_id, row["locus"])
            print(f"\n[{shown}] {reference}   (id: {row['id']})")
            print(f"    {textwrap.fill(row['text'][:340], 74, subsequent_indent='    ')}")
            if len(row["text"]) > 340:
                print("    …")
            print(f"    source: {row['source_url']}")
            print("    [ ] text appears at this reference in the source")
        print()

    print("=" * 78)
    print(f"{shown} passages sampled across {len(store.stats())} works.")
    print()
    print("If every box checks out, the numbering is trustworthy and you can")
    print("record the sign-off in docs/product-design/16-corpus-sign-off.md.")
    print("If any passage sits at the wrong reference, STOP — every citation in")
    print("that work is suspect. Report the work and the wrong reference.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m stoic.ingest")
    parser.add_argument("--corpus", help="path to the corpus database")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="download and parse the source texts")
    build.add_argument(
        "--only", nargs="*", choices=sorted(catalog.WORKS), help="limit to these works"
    )
    build.add_argument(
        "--offline", action="store_true", help="use only already-cached pages"
    )
    build.set_defaults(func=cmd_build)

    verify = sub.add_parser("verify", help="check a built corpus for integrity")
    verify.set_defaults(func=cmd_verify)

    stats = sub.add_parser("stats", help="show passage counts per work")
    stats.set_defaults(func=cmd_stats)

    sample = sub.add_parser(
        "sample", help="print passages beside their sources, for spot-checking"
    )
    sample.add_argument("--count", type=int, default=8, help="roughly how many to show")
    sample.add_argument("--seed", type=int, default=1, help="sample seed, for a repeatable set")
    sample.set_defaults(func=cmd_sample)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
