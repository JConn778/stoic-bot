"""CLI:  python -m stoic.ingest {build|verify|stats}"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from stoic import catalog
from stoic.config import REPO_ROOT, load_settings
from stoic.corpus import CorpusStore, CorpusUnavailable
from stoic.ingest.build import build_corpus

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

    problems = 0
    for work_id, work in catalog.WORKS.items():
        count = store.count(work_id)
        loci = {
            row["locus"]
            for row in store.conn.execute(
                "SELECT DISTINCT locus FROM passages WHERE work_id = ?", (work_id,)
            )
        }
        flag = " "
        if count < work.expected_min_passages:
            flag = "!"
            problems += 1
        print(
            f" {flag} {work.title:<38} {count:>5} passages  "
            f"{len(loci):>4} distinct references"
        )

    # Every passage must carry a resolvable source link.
    orphans = store.conn.execute(
        "SELECT COUNT(*) AS n FROM passages WHERE source_url NOT LIKE 'http%'"
    ).fetchone()["n"]
    if orphans:
        problems += 1
        print(f"\n ! {orphans} passages have no usable source URL")

    print()
    if problems:
        print(f"{problems} problem(s) found. Re-run `make corpus`.")
        return 1
    print("Corpus verified: every passage is numbered and linkable.")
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

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
