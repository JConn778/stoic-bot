"""What you brought, and what came back — kept, so it can be looked at again.

Everything else here is stateless: ask a question, get a verified answer, close
the tab, it is gone. That is fine for an oracle and wrong for a practice. The
daily challenge exists to encourage acting rather than only reacting, and a
practice you cannot look back on is not one.

Two decisions worth stating, because both are easy to get wrong.

**It lives outside the project directory.** `~/.stoic-bot/journal.sqlite3`, not
`data/`. The corpus is a build artifact — deleted by `make clean`, rebuilt in a
second, git-ignored. A journal is the opposite: it cannot be regenerated, and
losing it is the only truly unrecoverable thing this program can do. Updating by
replacing the project folder is a normal way to update, and anything kept inside
it would be destroyed each time.

**Failing to write is never fatal.** If the path is unwritable — a read-only
home, a full disk, a locked file — Stoic-bot still answers. A journal is worth
having and not worth refusing to run over.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    at          TEXT NOT NULL,          -- ISO-8601 UTC
    day         TEXT NOT NULL,          -- local date, for grouping
    kind        TEXT NOT NULL,          -- 'challenge' | 'counsel' | 'room'
    form_id     TEXT,                   -- challenge form, when kind='challenge'
    theme       TEXT,
    asked       TEXT,                   -- what was put to them, or their question
    said        TEXT,                   -- what they wrote back
    reply       TEXT,                   -- what came back
    speaker     TEXT,
    citations   TEXT NOT NULL DEFAULT '[]',
    grounded    INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS entries_day ON entries(day);
CREATE INDEX IF NOT EXISTS entries_theme ON entries(theme);
"""


@dataclass(frozen=True)
class Entry:
    id: int
    at: str
    day: str
    kind: str
    form_id: str | None
    theme: str | None
    asked: str
    said: str
    reply: str
    speaker: str
    citations: list
    grounded: bool

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Entry":
        return cls(
            id=row["id"],
            at=row["at"],
            day=row["day"],
            kind=row["kind"],
            form_id=row["form_id"],
            theme=row["theme"],
            asked=row["asked"] or "",
            said=row["said"] or "",
            reply=row["reply"] or "",
            speaker=row["speaker"] or "",
            citations=json.loads(row["citations"] or "[]"),
            grounded=bool(row["grounded"]),
        )


class Journal:
    """A record of what was asked and answered. Never raises on write."""

    def __init__(self, conn: sqlite3.Connection, path: Path):
        self.conn = conn
        self.path = path
        self.conn.row_factory = sqlite3.Row
        # Council voices are generated on separate threads and each may record.
        # Same reasoning as CorpusStore: check_same_thread=False permits sharing
        # but does not make concurrent execute() calls safe.
        self._lock = threading.RLock()

    # ------------------------------------------------------------- opening

    @classmethod
    def open(cls, path: Path | str) -> "Journal | None":
        """Open or create the journal. Returns None if it cannot be written.

        None rather than an exception: every caller's correct response to an
        unwritable journal is to carry on without one, and making them each
        write that try/except invites one of them to get it wrong.
        """
        path = Path(path).expanduser()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(path), check_same_thread=False)
            conn.executescript(SCHEMA)
            conn.commit()
            return cls(conn, path)
        except (OSError, sqlite3.Error):
            return None

    # ------------------------------------------------------------- writing

    def record(
        self,
        *,
        kind: str,
        asked: str = "",
        said: str = "",
        reply: str = "",
        speaker: str = "",
        form_id: str | None = None,
        theme: str | None = None,
        citations: list | None = None,
        grounded: bool = True,
        now: datetime | None = None,
    ) -> int | None:
        """Append one entry. Returns its id, or None if the write failed."""
        moment = now or datetime.now(timezone.utc)
        try:
            with self._lock:
                cur = self.conn.execute(
                    "INSERT INTO entries "
                    "(at, day, kind, form_id, theme, asked, said, reply, speaker,"
                    " citations, grounded) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        moment.isoformat(),
                        moment.astimezone().date().isoformat(),
                        kind,
                        form_id,
                        theme,
                        asked,
                        said,
                        reply,
                        speaker,
                        json.dumps(citations or []),
                        int(grounded),
                    ),
                )
                self.conn.commit()
                return cur.lastrowid
        except sqlite3.Error:
            # A journal that cannot be written is not a reason to lose the
            # answer the person is waiting for.
            return None

    # ------------------------------------------------------------- reading

    def recent(self, limit: int = 20, kind: str | None = None) -> list[Entry]:
        sql = "SELECT * FROM entries"
        params: list = []
        if kind:
            sql += " WHERE kind = ?"
            params.append(kind)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            return [Entry.from_row(r) for r in self.conn.execute(sql, params)]

    def on_day(self, day: str) -> list[Entry]:
        with self._lock:
            return [
                Entry.from_row(r)
                for r in self.conn.execute(
                    "SELECT * FROM entries WHERE day = ? ORDER BY id", (day,)
                )
            ]

    def by_theme(self, theme: str, limit: int = 20) -> list[Entry]:
        """Earlier entries on the same theme — what this is for.

        Being asked about attention again is more useful when you can see what
        you said about it three weeks ago.
        """
        with self._lock:
            return [
                Entry.from_row(r)
                for r in self.conn.execute(
                    "SELECT * FROM entries WHERE theme = ? ORDER BY id DESC LIMIT ?",
                    (theme, limit),
                )
            ]

    def recent_pairings(self, days: int = 21) -> list[tuple[str, str]]:
        """(form_id, theme) posed recently, so the same one is not posed again.

        The day's challenge draws form and theme from independent hashes of the
        date, which repeats a pairing roughly once a fortnight. With a record of
        what was actually posed, that can simply be avoided.
        """
        try:
            with self._lock:
                rows = self.conn.execute(
                    "SELECT DISTINCT form_id, theme FROM entries "
                    "WHERE kind = 'challenge' AND form_id IS NOT NULL "
                    "ORDER BY id DESC LIMIT ?",
                    (days,),
                ).fetchall()
        except sqlite3.Error:
            # As in `related`: this feeds the day's challenge, and an unreadable
            # journal should cost the de-duplication, not the challenge.
            return []
        return [(r["form_id"], r["theme"]) for r in rows if r["theme"]]

    def related(self, query: str, limit: int = 3, *, scan: int = 300) -> list[Entry]:
        """Earlier entries that bear on what is being asked now.

        This is the thing the journal was for. Being asked about attention
        again is more useful when what you said about it three weeks ago is in
        the room; without this the journal only ever records, and a record
        nothing reads is a diary in a drawer.

        Matching reuses the retrieval vocabulary rather than inventing a second
        one, so "my temper" finds the evening you wrote about anger. The floor
        is deliberately high: a weak match dragged into the prompt is worse than
        no match, because it invites the model to connect two things that are
        not connected.
        """
        from stoic import challenges
        from stoic.textutil import content_words

        try:
            history = self.recent(scan)
        except sqlite3.Error:
            # Read paths that feed an answer swallow their errors for the same
            # reason writes do: a journal that cannot be read is not a reason to
            # lose the answer somebody is waiting for. The CLI's own reads are
            # left to raise, because there the error *is* the output.
            return []

        # The theme carries most of the weight. Two entries about the same thing
        # written a month apart rarely share many words - "I lost my temper"
        # and "I am angry" have only "I" in common - but they land on the same
        # theme, which is what makes this findable at all.
        theme = challenges.theme_for(query)
        wanted = set(content_words(query))

        scored: list[tuple[int, Entry]] = []
        for entry in history:
            if not (entry.said or entry.asked):
                continue
            words = set(content_words(f"{entry.asked} {entry.said}"))
            overlap = len(wanted & words)
            same_theme = bool(theme) and entry.theme == theme
            if not same_theme and overlap < 3:
                # Without a shared theme, a couple of shared words is
                # coincidence, and a weak match dragged into the prompt is
                # worse than none: it invites the model to connect two things
                # that are not connected.
                continue
            scored.append((overlap + (5 if same_theme else 0), entry))

        scored.sort(key=lambda pair: (pair[0], pair[1].id), reverse=True)
        return [entry for _, entry in scored[:limit]]

    def count(self) -> int:
        with self._lock:
            return self.conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]

    def days(self) -> list[tuple[str, int]]:
        """Every day with something in it, newest first."""
        with self._lock:
            return [
                (r["day"], r["n"])
                for r in self.conn.execute(
                    "SELECT day, COUNT(*) AS n FROM entries "
                    "GROUP BY day ORDER BY day DESC"
                )
            ]

    # ------------------------------------------------------------ managing

    def export(self) -> str:
        """The whole journal as JSON. It is yours; you should be able to take it."""
        with self._lock:
            rows = self.conn.execute("SELECT * FROM entries ORDER BY id").fetchall()
        return json.dumps(
            [
                {k: (json.loads(r["citations"]) if k == "citations" else r[k])
                 for k in r.keys()}
                for r in rows
            ],
            indent=2,
            ensure_ascii=False,
        )

    def forget(self, entry_id: int) -> bool:
        with self._lock:
            cur = self.conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
            self.conn.commit()
            return cur.rowcount > 0

    def forget_all(self) -> int:
        with self._lock:
            cur = self.conn.execute("DELETE FROM entries")
            self.conn.commit()
            return cur.rowcount
