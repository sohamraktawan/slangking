"""SQLite persistence: the term watchlist, daily volumes, and run history."""

import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

from slangking.detector import Reading, lead_time_stats
from slangking.schemas import DecodedSlang, LeadTimeStats, TermRecord, TermStatus

SCHEMA = """
CREATE TABLE IF NOT EXISTS terms (
    term           TEXT PRIMARY KEY,
    meaning        TEXT,
    part_of_speech TEXT,
    vibe           TEXT,
    origin         TEXT,
    example        TEXT,
    confidence     REAL,
    status         TEXT NOT NULL DEFAULT 'tracking',
    first_seen     TEXT NOT NULL,
    first_flagged  TEXT,
    mainstream_at  TEXT,
    last_growth    REAL,
    last_volume    REAL
);
CREATE TABLE IF NOT EXISTS daily_counts (
    term  TEXT NOT NULL REFERENCES terms(term),
    day   TEXT NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY (term, day)
);
CREATE TABLE IF NOT EXISTS runs (
    run_date    TEXT PRIMARY KEY,
    posts_seen  INTEGER NOT NULL,
    new_terms   INTEGER NOT NULL,
    measured    INTEGER NOT NULL,
    flagged     INTEGER NOT NULL,
    finished_at TEXT NOT NULL
);
"""


def _d(v: str | None) -> date | None:
    return date.fromisoformat(v) if v else None


class Store:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: LangGraph may run nodes on worker threads (graph is sequential)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    # --- terms ---

    def known_terms(self, terms: list[str]) -> set[str]:
        if not terms:
            return set()
        q = f"SELECT term FROM terms WHERE term IN ({','.join('?' * len(terms))})"
        return {r["term"] for r in self.conn.execute(q, terms)}

    def add_term(self, s: DecodedSlang, first_seen: date) -> None:
        with self.conn:
            self.conn.execute(
                """INSERT OR IGNORE INTO terms
                   (term, meaning, part_of_speech, vibe, origin, example, confidence, first_seen)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    s.term.strip().lower(),
                    s.meaning,
                    s.part_of_speech,
                    s.vibe,
                    s.origin,
                    s.example,
                    s.confidence,
                    first_seen.isoformat(),
                ),
            )

    def watchlist(self, limit: int) -> list[str]:
        """Terms still worth measuring: rising first, then newest. Mainstream terms drop off."""
        rows = self.conn.execute(
            """SELECT term FROM terms WHERE status != 'mainstream'
               ORDER BY status = 'rising' DESC, first_seen DESC, term LIMIT ?""",
            (limit,),
        )
        return [r["term"] for r in rows]

    def get(self, term: str) -> TermRecord | None:
        r = self.conn.execute("SELECT * FROM terms WHERE term = ?", (term,)).fetchone()
        return self._record(r) if r else None

    def by_status(self, status: TermStatus) -> list[TermRecord]:
        rows = self.conn.execute(
            "SELECT * FROM terms WHERE status = ? ORDER BY last_growth DESC", (status.value,)
        )
        return [self._record(r) for r in rows]

    @staticmethod
    def _record(r: sqlite3.Row) -> TermRecord:
        return TermRecord(
            term=r["term"],
            meaning=r["meaning"],
            vibe=r["vibe"],
            status=TermStatus(r["status"]),
            first_seen=_d(r["first_seen"]),
            first_flagged=_d(r["first_flagged"]),
            mainstream_at=_d(r["mainstream_at"]),
            last_growth=r["last_growth"],
            last_volume=r["last_volume"],
        )

    # --- volumes ---

    def upsert_counts(self, term: str, counts: list[tuple[date, int]]) -> None:
        with self.conn:
            self.conn.executemany(
                "INSERT OR REPLACE INTO daily_counts (term, day, count) VALUES (?, ?, ?)",
                [(term, d.isoformat(), c) for d, c in counts],
            )

    def series(self, term: str, before: date, days: int) -> list[int]:
        """Daily counts for the `days` complete days before `before`, oldest first."""
        rows = self.conn.execute(
            """SELECT count FROM daily_counts WHERE term = ? AND day < ?
               ORDER BY day DESC LIMIT ?""",
            (term, before.isoformat(), days),
        ).fetchall()
        return [r["count"] for r in reversed(rows)]

    # --- trend state ---

    def apply_reading(self, term: str, reading: Reading, as_of: date) -> tuple[bool, bool]:
        """Persist a reading. Returns (newly_flagged, newly_mainstream).

        first_flagged and mainstream_at are write-once, and mainstream is terminal, so lead
        times can't be rewritten by later runs. A term that is already mainstream when first
        measured is never counted as flagged.
        """
        rec = self.get(term)
        if rec is None or rec.status == TermStatus.MAINSTREAM:
            return False, False
        newly_flagged = reading.status == TermStatus.RISING and rec.first_flagged is None
        newly_mainstream = reading.status == TermStatus.MAINSTREAM
        with self.conn:
            self.conn.execute(
                """UPDATE terms SET status = ?, last_growth = ?, last_volume = ?,
                       first_flagged = CASE WHEN ? THEN ? ELSE first_flagged END,
                       mainstream_at = CASE WHEN ? THEN ? ELSE mainstream_at END
                   WHERE term = ?""",
                (
                    reading.status.value,
                    reading.growth,
                    reading.recent_volume,
                    newly_flagged,
                    as_of.isoformat(),
                    newly_mainstream,
                    as_of.isoformat(),
                    term,
                ),
            )
        return newly_flagged, newly_mainstream

    def lead_time_stats(self) -> LeadTimeStats:
        rows = self.conn.execute(
            "SELECT first_flagged, mainstream_at FROM terms WHERE first_flagged IS NOT NULL"
        )
        return lead_time_stats([(_d(r["first_flagged"]), _d(r["mainstream_at"])) for r in rows])

    # --- runs ---

    def record_run(
        self, run_date: date, posts_seen: int, new_terms: int, measured: int, flagged: int
    ) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO runs VALUES (?, ?, ?, ?, ?, ?)",
                (
                    run_date.isoformat(),
                    posts_seen,
                    new_terms,
                    measured,
                    flagged,
                    datetime.now(UTC).isoformat(timespec="seconds"),
                ),
            )
