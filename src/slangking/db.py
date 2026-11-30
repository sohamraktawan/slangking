"""SQLite storage.

Plain SQL with ? placeholders and no SQLite-only features, so a later move to Postgres
is mostly a driver swap. Each stage adds its own tables to SCHEMA.
"""

import sqlite3
from datetime import date
from pathlib import Path

from slangking.sources.base import Post

SCHEMA = """
CREATE TABLE IF NOT EXISTS llm_calls (
    id          INTEGER PRIMARY KEY,
    provider    TEXT    NOT NULL,
    model       TEXT    NOT NULL,
    purpose     TEXT    NOT NULL,
    latency_ms  INTEGER NOT NULL,
    created_at  TEXT    NOT NULL
);

-- Raw posts from every source. Not public: the safety filter runs before anything is shown.
CREATE TABLE IF NOT EXISTS posts (
    platform          TEXT NOT NULL,
    id                TEXT NOT NULL,
    author_id         TEXT NOT NULL,
    author_handle     TEXT NOT NULL,
    author_created_at TEXT NOT NULL,
    text              TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    collected_on      TEXT NOT NULL,
    community         TEXT NOT NULL,
    query             TEXT NOT NULL,
    PRIMARY KEY (platform, id)
);
CREATE INDEX IF NOT EXISTS posts_collected_on ON posts (collected_on);

-- One row per call to a source: what we read and what it cost.
CREATE TABLE IF NOT EXISTS api_usage (
    id             INTEGER PRIMARY KEY,
    day            TEXT    NOT NULL,
    platform       TEXT    NOT NULL,
    community      TEXT    NOT NULL,
    endpoint       TEXT    NOT NULL,
    query          TEXT    NOT NULL,
    posts_returned INTEGER NOT NULL,
    est_cost_usd   REAL    NOT NULL,
    created_at     TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS api_usage_day ON api_usage (day, platform);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    """Open the database (creating its folder if needed) and make sure tables exist."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["model"]
    conn.execute("PRAGMA foreign_keys = ON")
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create any missing tables. Safe to run many times."""
    conn.executescript(SCHEMA)
    conn.commit()


def log_llm_call(
    conn: sqlite3.Connection,
    provider: str,
    model: str,
    purpose: str,
    latency_ms: int,
    created_at: str,
) -> None:
    conn.execute(
        "INSERT INTO llm_calls (provider, model, purpose, latency_ms, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (provider, model, purpose, latency_ms, created_at),
    )
    conn.commit()


def save_posts(
    conn: sqlite3.Connection, posts: list[Post], collected_on: date, community: str, query: str
) -> int:
    """Store posts, skipping ones we already have. Returns how many were new."""
    before = conn.total_changes
    conn.executemany(
        "INSERT INTO posts (platform, id, author_id, author_handle, author_created_at, text,"
        " created_at, collected_on, community, query)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        " ON CONFLICT (platform, id) DO NOTHING",
        [
            (
                p.platform,
                p.id,
                p.author_id,
                p.author_handle,
                p.author_created_at.isoformat(),
                p.text,
                p.created_at.isoformat(),
                collected_on.isoformat(),
                community,
                query,
            )
            for p in posts
        ],
    )
    conn.commit()
    return conn.total_changes - before


def log_api_call(
    conn: sqlite3.Connection,
    day: date,
    platform: str,
    community: str,
    endpoint: str,
    query: str,
    posts_returned: int,
    est_cost_usd: float,
    created_at: str,
) -> None:
    conn.execute(
        "INSERT INTO api_usage (day, platform, community, endpoint, query, posts_returned,"
        " est_cost_usd, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            day.isoformat(),
            platform,
            community,
            endpoint,
            query,
            posts_returned,
            est_cost_usd,
            created_at,
        ),
    )
    conn.commit()


def posts_read(
    conn: sqlite3.Connection,
    day: date,
    platform: str | None = None,
    community: str | None = None,
) -> int:
    """How many posts we already read on `day`, optionally for one platform or community."""
    sql = "SELECT COALESCE(SUM(posts_returned), 0) FROM api_usage WHERE day = ?"
    params: list = [day.isoformat()]
    if platform is not None:
        sql += " AND platform = ?"
        params.append(platform)
    if community is not None:
        sql += " AND community = ?"
        params.append(community)
    return conn.execute(sql, params).fetchone()[0]


def usage_summary(conn: sqlite3.Connection, day: date) -> list[sqlite3.Row]:
    """Calls, posts and estimated cost per platform and community for one day."""
    return conn.execute(
        "SELECT platform, community, COUNT(*) AS calls, SUM(posts_returned) AS posts,"
        " SUM(est_cost_usd) AS cost FROM api_usage WHERE day = ?"
        " GROUP BY platform, community ORDER BY platform, community",
        (day.isoformat(),),
    ).fetchall()
