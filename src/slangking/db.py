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
    purpose       TEXT    NOT NULL,
    latency_ms    INTEGER NOT NULL,
    input_tokens  INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,  -- includes any thinking tokens
    created_at    TEXT    NOT NULL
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

-- Terms that passed the safety filter. Unsafe terms never get a row here.
CREATE TABLE IF NOT EXISTS terms (
    term          TEXT PRIMARY KEY,
    status        TEXT NOT NULL,  -- 'candidate' for now; lifecycle states come in Stage 5
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL,
    scout_reason  TEXT NOT NULL
);

-- Which posts use which term (only posts that passed the word list).
CREATE TABLE IF NOT EXISTS term_posts (
    term      TEXT NOT NULL REFERENCES terms (term),
    platform  TEXT NOT NULL,
    post_id   TEXT NOT NULL,
    PRIMARY KEY (term, platform, post_id),
    FOREIGN KEY (platform, post_id) REFERENCES posts (platform, id)
);

-- Every safety decision, safe or not. Training data for a future fine-tuned model.
CREATE TABLE IF NOT EXISTS safety_checks (
    id          INTEGER PRIMARY KEY,
    term        TEXT    NOT NULL,
    unsafe      INTEGER NOT NULL,  -- 0 or 1
    category    TEXT    NOT NULL,
    reason      TEXT    NOT NULL,
    checked_by  TEXT    NOT NULL,  -- 'blocklist' or the model name
    checked_at  TEXT    NOT NULL
);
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
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> None:
    conn.execute(
        "INSERT INTO llm_calls (provider, model, purpose, latency_ms, input_tokens,"
        " output_tokens, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (provider, model, purpose, latency_ms, input_tokens, output_tokens, created_at),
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


def last_llm_call_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COALESCE(MAX(id), 0) FROM llm_calls").fetchone()[0]


def llm_usage_since(conn: sqlite3.Connection, after_id: int) -> list[sqlite3.Row]:
    """Calls and tokens per purpose for LLM calls logged after `after_id`."""
    return conn.execute(
        "SELECT purpose, COUNT(*) AS calls, SUM(input_tokens) AS input_tokens,"
        " SUM(output_tokens) AS output_tokens FROM llm_calls WHERE id > ?"
        " GROUP BY purpose ORDER BY purpose",
        (after_id,),
    ).fetchall()


def posts_on(conn: sqlite3.Connection, day: date) -> list[dict]:
    rows = conn.execute(
        "SELECT platform, id, author_handle, text FROM posts WHERE collected_on = ?"
        " ORDER BY platform, id",
        (day.isoformat(),),
    ).fetchall()
    return [dict(r) for r in rows]


def known_terms(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT term FROM terms")}


def blocked_terms(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT DISTINCT term FROM safety_checks WHERE unsafe = 1")}


def log_safety_check(
    conn: sqlite3.Connection,
    term: str,
    unsafe: bool,
    category: str,
    reason: str,
    checked_by: str,
    checked_at: str,
) -> None:
    conn.execute(
        "INSERT INTO safety_checks (term, unsafe, category, reason, checked_by, checked_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (term, int(unsafe), category, reason, checked_by, checked_at),
    )
    conn.commit()


def save_candidate(
    conn: sqlite3.Connection, term: str, reason: str, day: date, posts: list[dict]
) -> None:
    """Insert a new candidate or refresh a known one, then link its example posts."""
    conn.execute(
        "INSERT INTO terms (term, status, first_seen, last_seen, scout_reason)"
        " VALUES (?, 'candidate', ?, ?, ?)"
        " ON CONFLICT (term) DO UPDATE SET last_seen = excluded.last_seen",
        (term, day.isoformat(), day.isoformat(), reason),
    )
    conn.executemany(
        "INSERT INTO term_posts (term, platform, post_id) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
        [(term, p["platform"], p["id"]) for p in posts],
    )
    conn.commit()


def candidates_seen_on(conn: sqlite3.Connection, day: date) -> list[sqlite3.Row]:
    """Candidates seen on `day`, with distinct authors and one example post."""
    return conn.execute(
        "SELECT t.term, t.first_seen, t.scout_reason,"
        " COUNT(DISTINCT p.author_handle) AS authors, MIN(p.text) AS example"
        " FROM terms t"
        " JOIN term_posts tp ON tp.term = t.term"
        " JOIN posts p ON p.platform = tp.platform AND p.id = tp.post_id"
        " WHERE t.last_seen = ? AND p.collected_on = ?"
        " GROUP BY t.term ORDER BY authors DESC",
        (day.isoformat(), day.isoformat()),
    ).fetchall()
