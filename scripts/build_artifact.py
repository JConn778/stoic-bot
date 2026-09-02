#!/usr/bin/env python3
"""Assemble the hosted page: artifact/page.html + artifact/data.json.

    python3 scripts/build_artifact_data.py
    python3 scripts/build_artifact.py

Produces artifact/stoic-bot.html, which is what gets published. Kept separate
from the data step so the page can be edited and rebuilt without re-reading the
corpus.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "artifact"


def main() -> int:
    page = ART / "page.html"
    data = ART / "data.json"
    for f in (page, data):
        if not f.is_file():
            sys.exit(f"missing {f}. Run scripts/build_artifact_data.py first.")

    html = page.read_text(encoding="utf-8")
    if "__DATA__" not in html:
        sys.exit("artifact/page.html has no __DATA__ placeholder.")

    # "</" inside a <script type="application/json"> block would close the tag
    # early; nothing else needs escaping there.
    payload = data.read_text(encoding="utf-8").replace("</", "<\\/")
    out = ART / "stoic-bot.html"
    out.write_text(html.replace("__DATA__", payload), encoding="utf-8")

    size = out.stat().st_size / 1e6
    print(f"wrote {out}  ({size:.2f} MB)")
    if size > 16:
        sys.exit("over the 16 MB artifact limit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
