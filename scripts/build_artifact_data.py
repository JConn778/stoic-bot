#!/usr/bin/env python3
"""Export everything the hosted phone build needs, straight from this package.

The hosted page is a port: it reimplements retrieval and citation checking in
JavaScript so it can run with no server. A port drifts, and the parts most
worth not drifting — the prompts, the challenge forms, the lexicon, the
non-answer and clarifying-question patterns — are behaviour, not decoration.
Retyping them into JavaScript would guarantee two versions that disagree
quietly, which is the failure this project exists to prevent in its own domain.

So they are generated. Run this, rebuild the page, republish:

    python3 scripts/build_artifact_data.py --out artifact/data.json

What still has to be ported BY HAND, because it is logic rather than data:
retrieval, marker validation, the repair round, and the challenge flow. When
one of those changes in stoic/, the JavaScript in artifact/page.html needs the
same change. There is no way around that short of shipping Python to the
browser; naming it here is the next best thing.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

# Runnable as `python3 scripts/build_artifact_data.py` from the repository root
# without installing the package first, since nothing else here needs an
# install either.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stoic import catalog, challenges, citations, prompts, starters  # noqa: E402
from stoic.config import load_settings
from stoic.lexicon import CONCEPT_LEXICON
from stoic.textutil import STOPWORDS


def build(corpus_path: Path) -> dict:
    db = sqlite3.connect(corpus_path)
    db.row_factory = sqlite3.Row
    passages = [
        {
            "id": r["id"],
            "w": r["work_id"],
            "a": r["author_id"],
            "l": r["locus"],
            "text": r["text"],
            "url": r["source_url"],
            "ref": catalog.format_reference(r["work_id"], r["locus"]),
        }
        for r in db.execute("select * from passages order by rowid")
    ]
    if not passages:
        raise SystemExit(f"{corpus_path} has no passages. Run `make setup` first.")

    return {
        "passages": passages,
        "works": {
            w.id: {
                "title": w.title,
                "cite": w.cite_title,
                "author": w.author_id,
                "translator": w.translator,
                "year": w.translation_year,
            }
            for w in catalog.WORKS.values()
        },
        "authors": {
            a.id: {"name": a.name, "dates": a.dates, "note": a.note}
            for a in catalog.AUTHORS.values()
        },
        "authorWorks": catalog.AUTHOR_WORKS,
        "lexicon": [[list(t), list(v)] for t, v in CONCEPT_LEXICON],
        # Wording that presents something as Stoic teaching. The hosted build
        # requires a citation per claim, exactly as the Python does, so these
        # patterns are exported rather than retyped into JavaScript.
        "doctrinal": list(citations._DOCTRINAL),
        "stopwords": sorted(STOPWORDS),
        # The rail. Exported rather than retyped so the phone build offers the
        # same openings as the served app, in the same order.
        "starters": list(starters.STARTERS),
        "prompts": {
            "counsel": prompts.COUNSEL_SYSTEM,
            "synthesis": prompts.SYNTHESIS_SYSTEM,
            "challenge": prompts.CHALLENGE_SYSTEM,
            "challengeReply": prompts.CHALLENGE_REPLY_SYSTEM,
            "challengeClarify": prompts.CHALLENGE_CLARIFY_SYSTEM,
            "nonAnswerPress": prompts.NON_ANSWER_PRESS,
            "closeSentinel": prompts.CLOSE_SENTINEL,
            "noMaterial": prompts.NO_MATERIAL_MESSAGE,
            "verificationFailed": prompts.VERIFICATION_FAILED_MESSAGE,
        },
        "challenge": {
            "maxPresses": challenges.MAX_PRESSES,
            "forms": [
                {
                    "id": f.id,
                    "shape": f.shape,
                    "instruction": f.instruction,
                    "goodAnswer": f.good_answer,
                }
                for f in challenges.FORMS
            ],
            "themes": [{"theme": t, "query": q} for t, q in challenges.THEMES],
            "evasions": list(challenges._EVASIONS),
            "clarifying": list(challenges._CLARIFYING),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="artifact/data.json")
    parser.add_argument("--corpus", default=None)
    args = parser.parse_args()

    corpus = Path(args.corpus) if args.corpus else load_settings().corpus_path
    data = build(corpus)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(raw, encoding="utf-8")

    print(f"wrote {out}  ({len(raw.encode()) / 1e6:.2f} MB)")
    print(f"  {len(data['passages'])} passages")
    print(f"  {len(data['challenge']['forms'])} challenge forms, "
          f"{len(data['challenge']['themes'])} themes")
    print(f"  {len(data['challenge']['clarifying'])} clarifying-question patterns")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
