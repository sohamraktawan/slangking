"""SQLite storage.

Plain SQL with ? placeholders and no SQLite-only features, so a later move to Postgres
is mostly a driver swap. Each stage adds its own tables to SCHEMA.
"""

import json
import sqlite3
from datetime import UTC, date, datetime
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
    status        TEXT NOT NULL,  -- candidate | accepted | watchlist | discarded
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL,
    scout_reason  TEXT NOT NULL,
    status_reason TEXT NOT NULL DEFAULT '',
    status_day    TEXT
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

-- What the Investigator concluded about a term (one row per investigation).
CREATE TABLE IF NOT EXISTS investigations (
    id             INTEGER PRIMARY KEY,
    term           TEXT    NOT NULL REFERENCES terms (term),
    day            TEXT    NOT NULL,
    meaning        TEXT    NOT NULL,
    usage          TEXT    NOT NULL,
    confidence     REAL    NOT NULL,  -- 0..1
    evidence_note  TEXT    NOT NULL,
    example_posts  TEXT    NOT NULL,  -- JSON list of "platform:id"
    evidence_posts TEXT    NOT NULL DEFAULT '[]',  -- every post it read (for the Verifier)
    posts_read     INTEGER NOT NULL,
    tool_rounds    INTEGER NOT NULL,
    model          TEXT    NOT NULL,
    created_at     TEXT    NOT NULL
);

-- One row per Verifier run on a term.
CREATE TABLE IF NOT EXISTS verifications (
    id                    INTEGER PRIMARY KEY,
    term                  TEXT    NOT NULL,
    day                   TEXT    NOT NULL,
    mode                  TEXT    NOT NULL,  -- agent | fixed | none
    verdict               TEXT    NOT NULL,  -- accept | reject | disputed
    reason                TEXT    NOT NULL,
    checks                TEXT    NOT NULL,  -- JSON list of checks (name, measured, ...)
    reinvestigate_request TEXT,
    tool_calls            INTEGER NOT NULL,
    api_calls             INTEGER NOT NULL,
    input_tokens          INTEGER NOT NULL,
    output_tokens         INTEGER NOT NULL,
    cost_usd              REAL    NOT NULL,
    latency_ms            INTEGER NOT NULL,
    created_at            TEXT    NOT NULL
);

-- One row per Verifier tool call: which tool, why, what it measured, what it cost.
CREATE TABLE IF NOT EXISTS verifier_tool_calls (
    id               INTEGER PRIMARY KEY,
    verification_id  INTEGER NOT NULL REFERENCES verifications (id),
    tool             TEXT    NOT NULL,
    why              TEXT    NOT NULL,
    measured         TEXT    NOT NULL,
    effect           TEXT    NOT NULL,
    api_calls        INTEGER NOT NULL,
    input_tokens     INTEGER NOT NULL,
    output_tokens    INTEGER NOT NULL,
    latency_ms       INTEGER NOT NULL
);

-- Cache for paid or rate-limited lookups (web search, Wikipedia/Wikidata, arXiv). Not public.
CREATE TABLE IF NOT EXISTS lookup_cache (
    id          INTEGER PRIMARY KEY,
    kind        TEXT    NOT NULL,  -- web | entity | arxiv
    query       TEXT    NOT NULL,
    day         TEXT    NOT NULL,
    result      TEXT    NOT NULL,  -- JSON
    created_at  TEXT    NOT NULL
);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    """Open the database (creating its folder if needed) and make sure tables exist."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    # LangGraph's ToolNode runs tools in worker threads. check_same_thread=False lets
    # those threads use this connection, but only one at a time: the Investigator's tools
    # take a lock (see investigator_tools.py). Python's sqlite3 connection is not safe for
    # truly simultaneous use, even when the SQLite library itself is thread-safe.
    conn = sqlite3.connect(path, check_same_thread=False)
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


def link_posts(conn: sqlite3.Connection, term: str, posts: list[dict]) -> None:
    conn.executemany(
        "INSERT INTO term_posts (term, platform, post_id) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
        [(term, p["platform"], p["id"]) for p in posts],
    )
    conn.commit()


def search_posts_text(conn: sqlite3.Connection, term: str, until: date, limit: int) -> list[dict]:
    """Stored posts containing `term` (any case), collected on or before `until`, newest first."""
    pattern = "%" + _escape_like(term.lower()) + "%"
    rows = conn.execute(
        "SELECT platform, id, author_handle, text, collected_on FROM posts"
        " WHERE LOWER(text) LIKE ? ESCAPE '\\' AND collected_on <= ?"
        " ORDER BY collected_on DESC, id LIMIT ?",
        (pattern, until.isoformat(), limit),
    ).fetchall()
    return [dict(r) for r in rows]


def _escape_like(s: str) -> str:
    """In LIKE, % and _ are wildcards. Escape them so a term like "10%" is matched literally."""
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def term_history(conn: sqlite3.Connection, term: str) -> dict | None:
    """What we already know about a term, or None if it isn't in `terms`."""
    row = conn.execute(
        "SELECT t.first_seen, t.last_seen, COUNT(DISTINCT p.collected_on) AS days,"
        " COUNT(DISTINCT p.author_handle) AS authors, COUNT(p.id) AS posts"
        " FROM terms t"
        " LEFT JOIN term_posts tp ON tp.term = t.term"
        " LEFT JOIN posts p ON p.platform = tp.platform AND p.id = tp.post_id"
        " WHERE t.term = ? GROUP BY t.term",
        (term,),
    ).fetchone()
    if row is None:
        return None
    history = dict(row)
    last = conn.execute(
        "SELECT day, meaning, confidence FROM investigations WHERE term = ?"
        " ORDER BY id DESC LIMIT 1",
        (term,),
    ).fetchone()
    history["last_investigation"] = dict(last) if last else None
    return history


def investigated_terms(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT DISTINCT term FROM investigations")}


def save_investigation(
    conn: sqlite3.Connection,
    term: str,
    day: date,
    meaning: str,
    usage: str,
    confidence: float,
    evidence_note: str,
    example_keys: list[str],
    evidence_keys: list[str],
    posts_read: int,
    tool_rounds: int,
    model: str,
    created_at: str,
) -> None:
    conn.execute(
        "INSERT INTO investigations (term, day, meaning, usage, confidence, evidence_note,"
        " example_posts, evidence_posts, posts_read, tool_rounds, model, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            term,
            day.isoformat(),
            meaning,
            usage,
            confidence,
            evidence_note,
            json.dumps(example_keys),
            json.dumps(evidence_keys),
            posts_read,
            tool_rounds,
            model,
            created_at,
        ),
    )
    conn.commit()


def investigations_on(conn: sqlite3.Connection, day: date) -> list[dict]:
    """Investigations made on `day`, with their example post texts."""
    rows = conn.execute(
        "SELECT * FROM investigations WHERE day = ? ORDER BY confidence DESC", (day.isoformat(),)
    ).fetchall()
    out = []
    for r in rows:
        item = dict(r)
        item["examples"] = _texts(conn, json.loads(item["example_posts"]))
        out.append(item)
    return out


def save_verification(conn: sqlite3.Connection, tool_calls_log: list[dict], **row) -> int:
    """Store one Verifier run and its tool calls. Returns the verification id."""
    cur = conn.execute(
        "INSERT INTO verifications (term, day, mode, verdict, reason, checks,"
        " reinvestigate_request, tool_calls, api_calls, input_tokens, output_tokens, cost_usd,"
        " latency_ms, created_at) VALUES (:term, :day, :mode, :verdict, :reason, :checks,"
        " :reinvestigate_request, :tool_calls, :api_calls, :input_tokens, :output_tokens,"
        " :cost_usd, :latency_ms, :created_at)",
        {**row, "day": row["day"].isoformat(), "checks": json.dumps(row["checks"])},
    )
    vid = cur.lastrowid
    conn.executemany(
        "INSERT INTO verifier_tool_calls (verification_id, tool, why, measured, effect,"
        " api_calls, input_tokens, output_tokens, latency_ms) VALUES (:vid, :tool, :why,"
        " :measured, :effect, :api_calls, :input_tokens, :output_tokens, :latency_ms)",
        [{**c, "vid": vid, "measured": str(c["measured"])} for c in tool_calls_log],
    )
    conn.commit()
    return vid


def latest_verifications(conn: sqlite3.Connection) -> dict[str, dict]:
    """term -> its most recent Verifier run (checks parsed)."""
    rows = conn.execute(
        "SELECT * FROM verifications v WHERE id = (SELECT MAX(id) FROM verifications"
        " WHERE term = v.term)"
    ).fetchall()
    out = {}
    for r in rows:
        item = dict(r)
        item["checks"] = json.loads(item["checks"])
        out[r["term"]] = item
    return out


def tool_calls_for(conn: sqlite3.Connection, verification_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM verifier_tool_calls WHERE verification_id = ? ORDER BY id",
        (verification_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def latest_reports(conn: sqlite3.Connection) -> dict[str, dict]:
    """term -> its latest investigation as a Verifier report (meaning, evidence, examples)."""
    out = {}
    for term, inv in _latest_investigations(conn).items():
        out[term] = {
            "meaning": inv["meaning"],
            "confidence": inv["confidence"],
            "evidence": json.loads(inv["evidence_posts"]),
            "examples": _texts(conn, json.loads(inv["example_posts"])),
        }
    return out


def set_status(conn: sqlite3.Connection, term: str, status: str, reason: str, day: date) -> None:
    conn.execute(
        "UPDATE terms SET status = ?, status_reason = ?, status_day = ? WHERE term = ?",
        (status, reason, day.isoformat(), term),
    )
    conn.commit()


def terms_with_status(conn: sqlite3.Connection, status: str) -> set[str]:
    return {r[0] for r in conn.execute("SELECT term FROM terms WHERE status = ?", (status,))}


def remove_term(conn: sqlite3.Connection, term: str) -> None:
    """Take an unsafe term out of every public table (it stays only in safety_checks)."""
    conn.execute("DELETE FROM term_posts WHERE term = ?", (term,))
    conn.execute("DELETE FROM investigations WHERE term = ?", (term,))
    conn.execute("DELETE FROM terms WHERE term = ?", (term,))
    conn.commit()


def cached_lookup(conn: sqlite3.Connection, kind: str, query: str, day: date, max_age_days: int):
    """The latest cached result for (kind, query) at most max_age_days old, or None."""
    row = conn.execute(
        "SELECT day, result FROM lookup_cache WHERE kind = ? AND query = ? AND day <= ?"
        " ORDER BY id DESC LIMIT 1",
        (kind, query, day.isoformat()),
    ).fetchone()
    if row is None or (day - date.fromisoformat(row["day"])).days > max_age_days:
        return None
    return json.loads(row["result"])


def save_lookup(conn: sqlite3.Connection, kind: str, query: str, day: date, result) -> None:
    conn.execute(
        "INSERT INTO lookup_cache (kind, query, day, result, created_at) VALUES (?, ?, ?, ?, ?)",
        (kind, query, day.isoformat(), json.dumps(result), datetime.now(UTC).isoformat()),
    )
    conn.commit()


def term_author_stats(conn: sqlite3.Connection, term: str, until: date) -> list[dict]:
    """Every stored post containing `term` up to `until`, with author account age.

    For the Skeptic's plain-code stats; handles stay inside the database layer's callers
    and are never returned to the LLM or the API.
    """
    rows = conn.execute(
        "SELECT platform, id, author_handle, author_created_at, created_at, text, collected_on,"
        " query FROM posts"
        " WHERE LOWER(text) LIKE ? ESCAPE '\\' AND collected_on <= ?",
        ("%" + _escape_like(term.lower()) + "%", until.isoformat()),
    ).fetchall()
    return [dict(r) for r in rows]


def posts_per_day(conn: sqlite3.Connection, since: date, until: date) -> dict[str, int]:
    """How many posts we collected per day (the size of our daily sample)."""
    rows = conn.execute(
        "SELECT collected_on, COUNT(*) FROM posts WHERE collected_on BETWEEN ? AND ?"
        " AND community != 'investigator' GROUP BY collected_on",
        (since.isoformat(), until.isoformat()),
    ).fetchall()
    return {r[0]: r[1] for r in rows}


# --- Read-only queries for the web API. Only safe data: terms that passed the safety
# --- filter, their investigations, and example posts that passed the word list.
# --- Never author handles (we return counts, not who).

_TERM_STATS = (
    "SELECT t.term, t.first_seen, t.last_seen, t.status, t.status_reason,"
    " COUNT(DISTINCT p.collected_on) AS days_seen,"
    " COUNT(DISTINCT p.author_handle) AS accounts"
    " FROM terms t"
    " LEFT JOIN term_posts tp ON tp.term = t.term"
    " LEFT JOIN posts p ON p.platform = tp.platform AND p.id = tp.post_id"
)


def term_summaries(conn: sqlite3.Connection) -> list[dict]:
    """Every candidate term with its stats and latest investigation (if any)."""
    rows = conn.execute(_TERM_STATS + " GROUP BY t.term").fetchall()
    latest = _latest_investigations(conn)
    out = []
    for r in rows:
        item = _with_investigation(conn, dict(r), latest.get(r["term"]))
        item["example"] = item.pop("examples")[0] if item["examples"] else None
        out.append(item)
    out.sort(key=lambda t: (t["last_seen"], t["accounts"]), reverse=True)
    return out


def term_detail(conn: sqlite3.Connection, term: str, max_examples: int = 5) -> dict | None:
    row = conn.execute(_TERM_STATS + " WHERE t.term = ? GROUP BY t.term", (term,)).fetchone()
    if row is None:
        return None
    item = _with_investigation(conn, dict(row), _latest_investigations(conn).get(term))
    verification = latest_verifications(conn).get(term)
    item["checks"] = verification["checks"] if verification else []
    item["verifier_mode"] = verification["mode"] if verification else None
    # Top up the investigation's examples with other linked posts, all distinct texts.
    more = conn.execute(
        "SELECT DISTINCT p.text FROM term_posts tp"
        " JOIN posts p ON p.platform = tp.platform AND p.id = tp.post_id"
        " WHERE tp.term = ? ORDER BY p.collected_on DESC LIMIT 50",
        (term,),
    ).fetchall()
    for r in more:
        if len(item["examples"]) >= max_examples:
            break
        if r["text"] not in item["examples"]:
            item["examples"].append(r["text"])
    item["posts_per_day"] = [
        {"day": r["day"], "posts": r["posts"]}
        for r in conn.execute(
            "SELECT p.collected_on AS day, COUNT(*) AS posts FROM term_posts tp"
            " JOIN posts p ON p.platform = tp.platform AND p.id = tp.post_id"
            " WHERE tp.term = ? GROUP BY p.collected_on ORDER BY p.collected_on",
            (term,),
        )
    ]
    return item


def term_stats(conn: sqlite3.Connection, term: str) -> dict:
    """Days seen and distinct accounts among the term's linked posts."""
    row = conn.execute(_TERM_STATS + " WHERE t.term = ? GROUP BY t.term", (term,)).fetchone()
    return dict(row) if row else {"days_seen": 0, "accounts": 0}


def _latest_investigations(conn: sqlite3.Connection) -> dict[str, sqlite3.Row]:
    rows = conn.execute(
        "SELECT * FROM investigations i"
        " WHERE id = (SELECT MAX(id) FROM investigations WHERE term = i.term)"
    ).fetchall()
    return {r["term"]: r for r in rows}


def _with_investigation(conn, item: dict, inv: sqlite3.Row | None) -> dict:
    """Add the investigation's fields (or None if the term isn't investigated yet)."""
    item["meaning"] = inv["meaning"] if inv else None
    item["usage"] = inv["usage"] if inv else None
    item["confidence"] = inv["confidence"] if inv else None
    item["evidence_note"] = inv["evidence_note"] if inv else None
    item["examples"] = _texts(conn, json.loads(inv["example_posts"])) if inv else []
    if not item["examples"]:  # not investigated: fall back to one linked post
        row = conn.execute(
            "SELECT MIN(p.text) FROM term_posts tp"
            " JOIN posts p ON p.platform = tp.platform AND p.id = tp.post_id WHERE tp.term = ?",
            (item["term"],),
        ).fetchone()
        item["examples"] = [row[0]] if row[0] else []
    return item


def _texts(conn: sqlite3.Connection, keys: list[str]) -> list[str]:
    """Post texts for "platform:id" keys, skipping missing posts and repeated texts."""
    texts: list[str] = []
    for key in keys:
        platform, post_id = key.split(":", 1)
        row = conn.execute(
            "SELECT text FROM posts WHERE platform = ? AND id = ?", (platform, post_id)
        ).fetchone()
        if row and row["text"] not in texts:
            texts.append(row["text"])
    return texts
