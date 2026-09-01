"""A minimal, cached client for the English Wikisource MediaWiki API.

Only two calls are needed: list the subpages of a work, and fetch one page's
rendered HTML. Responses are cached on disk so that re-running a build does not
re-download the entire corpus, and so that a parser can be iterated on offline.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://en.wikisource.org/w/api.php"
PAGE_BASE = "https://en.wikisource.org/wiki/"
USER_AGENT = "stoic-bot/0.1 (public-domain philosophy corpus builder)"

# Wikisource asks for a modest request rate from scripted clients.
REQUEST_INTERVAL_SECONDS = 0.4


class SourceUnavailable(RuntimeError):
    """Raised when the upstream text cannot be fetched."""


class WikisourceClient:
    def __init__(self, cache_dir: Path | str, *, offline: bool = False):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.offline = offline
        self._last_request = 0.0

    # ------------------------------------------------------------------ http

    def _cache_path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
        return self.cache_dir / f"{digest}.json"

    def _get(self, params: dict[str, str]) -> dict:
        query = urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
        url = f"{API}?{query}"
        cached = self._cache_path(url)
        if cached.is_file():
            return json.loads(cached.read_text(encoding="utf-8"))
        if self.offline:
            raise SourceUnavailable(f"offline and not cached: {params}")

        elapsed = time.monotonic() - self._last_request
        if elapsed < REQUEST_INTERVAL_SECONDS:
            time.sleep(REQUEST_INTERVAL_SECONDS - elapsed)

        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - surfaced with context below
            raise SourceUnavailable(
                f"could not reach en.wikisource.org ({exc}). "
                "The corpus build needs outbound HTTPS to en.wikisource.org."
            ) from exc
        self._last_request = time.monotonic()

        if "error" in payload:
            raise SourceUnavailable(f"wikisource API error: {payload['error']}")
        cached.write_text(json.dumps(payload), encoding="utf-8")
        return payload

    # ------------------------------------------------------------------- api

    def subpages(self, root_title: str) -> list[str]:
        """All mainspace subpages of `root_title`, as full page titles."""
        titles: list[str] = []
        cont: dict[str, str] = {}
        while True:
            payload = self._get(
                {
                    "action": "query",
                    "generator": "allpages",
                    "gapprefix": f"{root_title}/",
                    "gapnamespace": "0",
                    "gaplimit": "500",
                    **cont,
                }
            )
            pages = payload.get("query", {}).get("allpages") or payload.get(
                "query", {}
            ).get("pages", [])
            titles.extend(p["title"] for p in pages)
            if "continue" in payload:
                cont = {k: str(v) for k, v in payload["continue"].items()}
            else:
                break
        return sorted(titles)

    def page_html(self, title: str) -> str:
        payload = self._get({"action": "parse", "page": title, "prop": "text"})
        parse = payload.get("parse")
        if not parse or "text" not in parse:
            raise SourceUnavailable(f"no rendered text for page {title!r}")
        text = parse["text"]
        return text if isinstance(text, str) else text.get("*", "")

    @staticmethod
    def page_url(title: str) -> str:
        return PAGE_BASE + urllib.parse.quote(title.replace(" ", "_"), safe="/:;,()'!")
