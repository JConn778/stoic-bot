"""SQLite-backed passage storage with FTS5/BM25 search.

SQLite's FTS5 extension ships with CPython, so the whole retrieval layer needs
no third-party dependency, no vector database and no network at query time.
For a corpus this size (a few thousand passages) BM25 over a lexically
expanded query is both fast and, importantly, auditable: you can always see
exactly why a passage was retrieved.
"""

from __future__ import annotations

import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from stoic.corpus.models import Passage

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS passages (
    rowid      INTEGER PRIMARY KEY,
    id         TEXT NOT NULL UNIQUE,
    work_id    TEXT NOT NULL,
    author_id  TEXT NOT NULL,
    locus      TEXT NOT NULL,
    part       INTEGER NOT NULL DEFAULT 0,
    ordinal    INTEGER NOT NULL DEFAULT 0,
    text       TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_passages_work ON passages(work_id);
CREATE INDEX IF NOT EXISTS idx_passages_author ON passages(author_id);

CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(
    text,
    content='passages',
    content_rowid='rowid',
    tokenize='porter unicode61'
);
"""


class CorpusUnavailable(RuntimeError):
    """Raised when the corpus database is missing or empty."""


@dataclass(frozen=True)
class SearchHit:
    passage: Passage
    score: float  # higher is a better match


def _row_to_passage(row: sqlite3.Row) -> Passage:
    return Passage(
        id=row["id"],
        work_id=row["work_id"],
        author_id=row["author_id"],
        locus=row["locus"],
        part=row["part"],
        text=row["text"],
        source_url=row["source_url"],
    )


def build_match_query(terms: Sequence[str]) -> str:
    """Turn free-text terms into a safe FTS5 MATCH expression.

    Every term is emitted as a quoted string literal, so user input can never
    be read as FTS5 operator syntax.
    """
    cleaned = []
    seen = set()
    for term in terms:
        token = re.sub(r'["\x00]', " ", term).strip()
        if not token or token.lower() in seen:
            continue
        seen.add(token.lower())
        cleaned.append(f'"{token}"')
    return " OR ".join(cleaned)


class CorpusStore:
    """Passage storage, safe to share across threads.

    Council mode generates voices on separate threads, and each one reads from
    this store. A sqlite3 connection opened with check_same_thread=False may be
    *used* from several threads, but concurrent execute() calls on it still race
    and raise "bad parameter or other API misuse". The lock below is what makes
    the sharing actually safe. Serialising reads costs nothing here: a BM25
    query over a few thousand rows is microseconds against a model call.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()

    def query(self, sql: str, params: Sequence = ()) -> list[sqlite3.Row]:
        """Run a read query under the connection lock."""
        with self._lock:
            return self.conn.execute(sql, tuple(params)).fetchall()

    # ---------------------------------------------------------------- opening

    @classmethod
    def create(cls, path: Path | str) -> "CorpusStore":
        """Open (creating if needed) a writable corpus at `path`."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path))
        conn.executescript(SCHEMA)
        return cls(conn)

    @classmethod
    def open(cls, path: Path | str) -> "CorpusStore":
        """Open an existing, populated corpus read-only-ish."""
        path = Path(path)
        if not path.is_file():
            raise CorpusUnavailable(
                f"No corpus at {path}. Build it first with:  make setup"
            )
        store = cls(sqlite3.connect(str(path), check_same_thread=False))
        if store.count() == 0:
            raise CorpusUnavailable(
                f"Corpus at {path} is empty. Rebuild it with:  make setup"
            )
        return store

    @classmethod
    def in_memory(cls) -> "CorpusStore":
        conn = sqlite3.connect(":memory:", check_same_thread=False)
        conn.executescript(SCHEMA)
        return cls(conn)

    # ---------------------------------------------------------------- writing

    def add_passages(self, passages: Iterable[Passage]) -> int:
        rows = [
            (p.id, p.work_id, p.author_id, p.locus, p.part, i, p.text, p.source_url)
            for i, p in enumerate(passages)
        ]
        if not rows:
            return 0
        with self._lock:
            self.conn.executemany(
            "INSERT OR REPLACE INTO passages"
            " (id, work_id, author_id, locus, part, ordinal, text, source_url)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
        return len(rows)

    def replace_work(self, work_id: str, passages: Iterable[Passage]) -> int:
        """Swap in a freshly ingested work, so rebuilds are idempotent."""
        with self._lock:
            self.conn.execute("DELETE FROM passages WHERE work_id = ?", (work_id,))
        return self.add_passages(passages)

    def finalize(self) -> None:
        """Rebuild the full-text index and commit. Call once after ingestion."""
        with self._lock:
            self.conn.execute("INSERT INTO passages_fts(passages_fts) VALUES('rebuild')")
            self.conn.commit()

    def set_meta(self, key: str, value: str) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value)
            )
            self.conn.commit()

    def get_meta(self, key: str) -> str | None:
        rows = self.query("SELECT value FROM meta WHERE key = ?", (key,))
        return rows[0]["value"] if rows else None

    # ---------------------------------------------------------------- reading

    def count(self, work_id: str | None = None) -> int:
        if work_id:
            sql = "SELECT COUNT(*) AS n FROM passages WHERE work_id = ?"
            return self.query(sql, (work_id,))[0]["n"]
        return self.query("SELECT COUNT(*) AS n FROM passages")[0]["n"]

    def stats(self) -> dict[str, int]:
        rows = self.query(
            "SELECT work_id, COUNT(*) AS n FROM passages GROUP BY work_id ORDER BY work_id"
        )
        return {r["work_id"]: r["n"] for r in rows}

    def get(self, passage_id: str) -> Passage | None:
        rows = self.query("SELECT * FROM passages WHERE id = ?", (passage_id,))
        return _row_to_passage(rows[0]) if rows else None

    def get_many(self, passage_ids: Sequence[str]) -> list[Passage]:
        if not passage_ids:
            return []
        marks = ",".join("?" * len(passage_ids))
        rows = self.query(f"SELECT * FROM passages WHERE id IN ({marks})", passage_ids)
        by_id = {r["id"]: _row_to_passage(r) for r in rows}
        return [by_id[pid] for pid in passage_ids if pid in by_id]

    def locus_passages(self, work_id: str, locus: str) -> list[Passage]:
        """Every chunk belonging to one canonical locus, in reading order."""
        rows = self.query(
            "SELECT * FROM passages WHERE work_id = ? AND locus = ? ORDER BY part",
            (work_id, locus),
        )
        return [_row_to_passage(r) for r in rows]

    def search(
        self,
        terms: Sequence[str],
        *,
        work_ids: Sequence[str] | None = None,
        limit: int = 20,
    ) -> list[SearchHit]:
        """BM25 search, optionally restricted to a set of works."""
        match = build_match_query(terms)
        if not match:
            return []

        sql = [
            "SELECT p.*, bm25(passages_fts) AS score",
            "FROM passages_fts JOIN passages p ON p.rowid = passages_fts.rowid",
            "WHERE passages_fts MATCH ?",
        ]
        params: list[object] = [match]
        if work_ids is not None:
            # An empty restriction means "no works are permitted", not "no
            # restriction". Treating it as the latter would let a philosopher
            # with nothing in the corpus cite everyone else's passages.
            if not work_ids:
                return []
            marks = ",".join("?" * len(work_ids))
            sql.append(f"AND p.work_id IN ({marks})")
            params.extend(work_ids)
        sql.append("ORDER BY score LIMIT ?")
        params.append(limit)

        try:
            rows = self.query(" ".join(sql), params)
        except sqlite3.OperationalError:
            # A malformed MATCH expression must never take the app down.
            return []

        # bm25() returns negative values, more negative meaning a better match.
        return [SearchHit(passage=_row_to_passage(r), score=-r["score"]) for r in rows]

    def close(self) -> None:
        with self._lock:
            self.conn.close()
