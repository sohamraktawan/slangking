"""SQLite storage.

Plain SQL with ? placeholders and no SQLite-only features, so a later move to Postgres
is mostly a driver swap. Each stage adds its own tables to SCHEMA.
"""

import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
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
    status        TEXT NOT NULL,  -- candidate | rising | too_early | not_rising | published
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL,
    scout_reason  TEXT NOT NULL,  -- the latest, with today's counts
    status_reason TEXT NOT NULL DEFAULT '',
    status_day    TEXT,
    recheck_on    TEXT            -- too_early: when the Investigator looks again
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

-- The Investigator's verdicts: is the term rising slang? (one row per investigation)
CREATE TABLE IF NOT EXISTS investigations (
    id          INTEGER PRIMARY KEY,
    term        TEXT    NOT NULL REFERENCES terms (term),
    day         TEXT    NOT NULL,
    verdict     TEXT    NOT NULL,  -- rising | too_early | not_rising
    kind        TEXT    NOT NULL,  -- new_slang | mainstream | jargon | ...
    reason      TEXT    NOT NULL,
    confidence  REAL    NOT NULL,  -- 0..1
    recheck_on  TEXT,
    signals     TEXT    NOT NULL,  -- JSON: the numbers its tools measured (no handles)
    tool_rounds INTEGER NOT NULL,
    model       TEXT    NOT NULL,
    created_at  TEXT    NOT NULL
);

-- The Decoder's answers: what a rising term means (one row per decoding).
CREATE TABLE IF NOT EXISTS decodings (
    id             INTEGER PRIMARY KEY,
    term           TEXT    NOT NULL REFERENCES terms (term),
    day            TEXT    NOT NULL,
    meaning        TEXT    NOT NULL,
    usage          TEXT    NOT NULL,
    who_uses_it    TEXT    NOT NULL,
    other_senses   TEXT    NOT NULL,  -- JSON list
    confidence     REAL    NOT NULL,  -- 0..1
    evidence_note  TEXT    NOT NULL,
    example_posts  TEXT    NOT NULL,  -- JSON list of "platform:id": the posts the examples
                                      -- are based on (internal, never published)
    examples       TEXT    NOT NULL DEFAULT '[]',  -- JSON list: sentences the Decoder wrote
    sources        TEXT    NOT NULL,  -- JSON list of web URLs (only ones a tool returned)
    posts_read     INTEGER NOT NULL,
    tool_rounds    INTEGER NOT NULL,
    model          TEXT    NOT NULL,
    created_at     TEXT    NOT NULL
);

-- Every tool call an agent made (what it looked at and what came back). Not public.
CREATE TABLE IF NOT EXISTS agent_tool_calls (
    id          INTEGER PRIMARY KEY,
    agent       TEXT    NOT NULL,  -- investigator | decoder
    term        TEXT    NOT NULL,
    day         TEXT    NOT NULL,
    tool        TEXT    NOT NULL,
    args        TEXT    NOT NULL,  -- JSON
    result      TEXT    NOT NULL   -- the start of what the tool returned
);

-- The published word lists: one row per term per day it is published, with a snapshot of
-- everything we know (what the website shows). Later the Lifecycle Manager adds to these.
CREATE TABLE IF NOT EXISTS publications (
    id          INTEGER PRIMARY KEY,
    day         TEXT    NOT NULL,
    term        TEXT    NOT NULL,
    snapshot    TEXT    NOT NULL,  -- JSON, public: passed the word list, no handles
    created_at  TEXT    NOT NULL,
    UNIQUE (day, term)
);

-- Every checklist answer (Scout and Investigator), with the checklist version and the knob
-- values used, so verdicts can be audited and compared across versions. Not public.
CREATE TABLE IF NOT EXISTS checklist_runs (
    id                INTEGER PRIMARY KEY,
    agent             TEXT    NOT NULL,  -- scout | investigator
    term              TEXT    NOT NULL,
    day               TEXT    NOT NULL,
    checklist_version TEXT    NOT NULL,
    knobs_version     TEXT    NOT NULL,
    knobs             TEXT    NOT NULL,  -- JSON: the knob values used
    signals           TEXT    NOT NULL,  -- JSON: the signals the agent saw
    answers           TEXT    NOT NULL,  -- JSON: the full answer (items, other, verdict, ...)
    verdict           TEXT    NOT NULL,
    confidence        REAL    NOT NULL,
    model             TEXT    NOT NULL,
    created_at        TEXT    NOT NULL
);

-- Everything an agent saw and did, step by step: the prompts, its thinking (a summary from
-- the API), its text, each tool call and its FULL result, and the final answer. One run =
-- one Scout batch or one Investigator/Decoder term. For reading its reasoning. Not public.
CREATE TABLE IF NOT EXISTS agent_trace (
    id          INTEGER PRIMARY KEY,
    agent       TEXT    NOT NULL,  -- scout | investigator | decoder
    run_id      TEXT    NOT NULL,  -- e.g. scout:2026-11-05:2, investigator:2026-11-05:yapflation
    term        TEXT    NOT NULL,  -- '' for a Scout batch (its answer lists the terms)
    day         TEXT    NOT NULL,
    step        INTEGER NOT NULL,  -- order within the run
    kind        TEXT    NOT NULL,  -- system | prompt | thinking | text | tool_call | tool_result
                                   -- | answer | forced
    content     TEXT    NOT NULL,  -- JSON
    created_at  TEXT    NOT NULL
);

-- Cache for paid or rate-limited lookups (web search, Wikipedia/Wikidata, arXiv). Not public.
-- The Lifecycle Manager's watchlist: every term marked rising joins it, and leaves when it
-- took off (went mainstream), died, or turned out to be a false alarm.
CREATE TABLE IF NOT EXISTS watchlist (
    term           TEXT PRIMARY KEY,
    added_on       TEXT NOT NULL,
    status         TEXT NOT NULL,  -- watching | left
    next_check_on  TEXT,           -- watching: when the Lifecycle Manager looks again
    outcome        TEXT,           -- left: took_off | dead | false_alarm
    left_on        TEXT
);

-- One row per lifecycle check of a watched term.
CREATE TABLE IF NOT EXISTS lifecycle_checks (
    id            INTEGER PRIMARY KEY,
    term          TEXT    NOT NULL,
    day           TEXT    NOT NULL,
    verdict       TEXT    NOT NULL,  -- still_rising | peaking | took_off | dead | false_alarm
    reason        TEXT    NOT NULL,
    confidence    REAL    NOT NULL,
    signals       TEXT    NOT NULL,  -- JSON: the numbers its tools measured (no handles)
    next_check_on TEXT,
    tool_rounds   INTEGER NOT NULL,
    model         TEXT    NOT NULL,
    created_at    TEXT    NOT NULL
);

-- The Improver's inbox: everything that happens to the watchlist. kind = joined | changed
-- (verdict differs from the last one) | left (the report holds the whole lifecycle).
CREATE TABLE IF NOT EXISTS lifecycle_feedback (
    id          INTEGER PRIMARY KEY,
    term        TEXT    NOT NULL,
    day         TEXT    NOT NULL,
    kind        TEXT    NOT NULL,
    verdict     TEXT    NOT NULL,
    report      TEXT    NOT NULL,  -- JSON
    created_at  TEXT    NOT NULL
);

-- Every web search an agent asked for: paid, cached (free) or refused (over the per-term
-- cap). Refused rows are for review: did the agents need more searches?
CREATE TABLE IF NOT EXISTS web_searches (
    id          INTEGER PRIMARY KEY,
    term        TEXT    NOT NULL,  -- the term being investigated or decoded
    day         TEXT    NOT NULL,
    agent       TEXT    NOT NULL,
    query       TEXT    NOT NULL,  -- what the agent searched for
    outcome     TEXT    NOT NULL,  -- paid | cached | refused
    created_at  TEXT    NOT NULL
);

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
    # those threads use this connection, but only one at a time: the agents' tools
    # share one lock (see agent_loop.py). Python's sqlite3 connection is not safe for
    # truly simultaneous use, even when the SQLite library itself is thread-safe.
    # timeout: wait up to 30 s for another process's write (the lifecycle daemon and a daily
    # run can use the same file) instead of failing with "database is locked".
    conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["model"]
    conn.execute("PRAGMA foreign_keys = ON")
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create any missing tables. Safe to run many times."""
    conn.executescript(SCHEMA)
    # Columns added after a table first existed (CREATE TABLE IF NOT EXISTS won't add them).
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(decodings)")}
    if "examples" not in columns:
        conn.execute("ALTER TABLE decodings ADD COLUMN examples TEXT NOT NULL DEFAULT '[]'")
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


AGENT_COMMUNITIES = ("investigator", "decoder")  # posts the agents fetched, not the sample


def posts_on(conn: sqlite3.Connection, day: date) -> list[dict]:
    """The day's collected sample (what the Scout reads): not posts the agents fetched."""
    rows = conn.execute(
        "SELECT platform, id, author_handle, text FROM posts WHERE collected_on = ?"
        " AND community NOT IN (?, ?) ORDER BY platform, id",
        (day.isoformat(), *AGENT_COMMUNITIES),
    ).fetchall()
    return [dict(r) for r in rows]


def sample_texts_between(conn: sqlite3.Connection, start: date, end: date) -> list[str]:
    """Texts of our collected sample from `start` to `end` (inclusive), not agent fetches."""
    rows = conn.execute(
        "SELECT text FROM posts WHERE collected_on BETWEEN ? AND ? AND community NOT IN (?, ?)",
        (start.isoformat(), end.isoformat(), *AGENT_COMMUNITIES),
    )
    return [r[0] for r in rows]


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
    """Insert a new candidate or refresh a known one (last seen, today's Scout reason),
    then link its posts. A known term keeps its status."""
    conn.execute(
        "INSERT INTO terms (term, status, first_seen, last_seen, scout_reason)"
        " VALUES (?, 'candidate', ?, ?, ?)"
        " ON CONFLICT (term) DO UPDATE SET last_seen = excluded.last_seen,"
        " scout_reason = excluded.scout_reason",
        (term, day.isoformat(), day.isoformat(), reason),
    )
    link_posts(conn, term, posts)


def candidates_seen_on(conn: sqlite3.Connection, day: date) -> list[sqlite3.Row]:
    """Candidates seen on `day` with their status and the Scout's reason."""
    return conn.execute(
        "SELECT term, first_seen, status, scout_reason FROM terms WHERE last_seen = ?"
        " ORDER BY term",
        (day.isoformat(),),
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


def authors_using(conn: sqlite3.Connection, term: str, before: str) -> set[str]:
    """Accounts of stored posts (any source) containing `term`, collected before `before`."""
    pattern = "%" + _escape_like(term.lower()) + "%"
    rows = conn.execute(
        "SELECT DISTINCT author_handle FROM posts WHERE LOWER(text) LIKE ? ESCAPE '\\'"
        " AND collected_on < ?",
        (pattern, before),
    )
    return {r[0] for r in rows}


def term_row(conn: sqlite3.Connection, term: str) -> dict | None:
    row = conn.execute("SELECT * FROM terms WHERE term = ?", (term,)).fetchone()
    return dict(row) if row else None


def scout_days(conn: sqlite3.Connection, term: str) -> int:
    """On how many days the Scout found the term in our daily sample."""
    return conn.execute(
        "SELECT COUNT(DISTINCT p.collected_on) FROM term_posts tp"
        " JOIN posts p ON p.platform = tp.platform AND p.id = tp.post_id"
        " WHERE tp.term = ? AND p.community NOT IN (?, ?)",
        (term, *AGENT_COMMUNITIES),
    ).fetchone()[0]


def set_status(
    conn: sqlite3.Connection,
    term: str,
    status: str,
    reason: str,
    day: date,
    recheck_on: date | None = None,
) -> None:
    conn.execute(
        "UPDATE terms SET status = ?, status_reason = ?, status_day = ?, recheck_on = ?"
        " WHERE term = ?",
        (status, reason, day.isoformat(), recheck_on.isoformat() if recheck_on else None, term),
    )
    conn.commit()


def terms_with_status(conn: sqlite3.Connection, status: str) -> list[str]:
    rows = conn.execute("SELECT term FROM terms WHERE status = ? ORDER BY term", (status,))
    return [r[0] for r in rows]


def due_rechecks(conn: sqlite3.Connection, day: date) -> list[str]:
    """too_early terms whose recheck day has come."""
    rows = conn.execute(
        "SELECT term FROM terms WHERE status = 'too_early' AND recheck_on <= ? ORDER BY recheck_on",
        (day.isoformat(),),
    )
    return [r[0] for r in rows]


def remove_term(conn: sqlite3.Connection, term: str) -> None:
    """Take an unsafe term out of every public table (it stays only in safety_checks)."""
    for table in ("term_posts", "investigations", "decodings", "publications", "terms",
                  "watchlist", "lifecycle_checks", "lifecycle_feedback"):  # fmt: skip
        conn.execute(f"DELETE FROM {table} WHERE term = ?", (term,))  # noqa: S608 (fixed names)
    conn.commit()


# --- Agents -------------------------------------------------------------------------------


def save_investigation(conn: sqlite3.Connection, **row) -> None:
    row = {**row, "day": row["day"].isoformat(), "signals": json.dumps(row["signals"])}
    row["recheck_on"] = row["recheck_on"].isoformat() if row["recheck_on"] else None
    conn.execute(
        "INSERT INTO investigations (term, day, verdict, kind, reason, confidence, recheck_on,"
        " signals, tool_rounds, model, created_at) VALUES (:term, :day, :verdict, :kind,"
        " :reason, :confidence, :recheck_on, :signals, :tool_rounds, :model, :created_at)",
        row,
    )
    conn.commit()


def latest_investigation(conn: sqlite3.Connection, term: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM investigations WHERE term = ? ORDER BY id DESC LIMIT 1", (term,)
    ).fetchone()
    if row is None:
        return None
    return {**dict(row), "signals": json.loads(row["signals"])}


def investigations_on(conn: sqlite3.Connection, day: date) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM investigations WHERE day = ? ORDER BY verdict, term", (day.isoformat(),)
    ).fetchall()
    return [{**dict(r), "signals": json.loads(r["signals"])} for r in rows]


def save_decoding(conn: sqlite3.Connection, **row) -> None:
    row = {**row, "day": row["day"].isoformat()}
    for key in ("other_senses", "examples", "example_posts", "sources"):
        row[key] = json.dumps(row[key])
    conn.execute(
        "INSERT INTO decodings (term, day, meaning, usage, who_uses_it, other_senses,"
        " confidence, evidence_note, examples, example_posts, sources, posts_read, tool_rounds,"
        " model, created_at) VALUES (:term, :day, :meaning, :usage, :who_uses_it,"
        " :other_senses, :confidence, :evidence_note, :examples, :example_posts, :sources,"
        " :posts_read, :tool_rounds, :model, :created_at)",
        row,
    )
    conn.commit()


def latest_decoding(conn: sqlite3.Connection, term: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM decodings WHERE term = ? ORDER BY id DESC LIMIT 1", (term,)
    ).fetchone()
    if row is None:
        return None
    item = dict(row)
    for key in ("other_senses", "examples", "example_posts", "sources"):
        item[key] = json.loads(item[key])
    return item


def save_tool_calls(
    conn: sqlite3.Connection, agent: str, term: str, day: date, calls: list[dict]
) -> None:
    conn.executemany(
        "INSERT INTO agent_tool_calls (agent, term, day, tool, args, result)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        [
            (agent, term, day.isoformat(), c["tool"], json.dumps(c["args"]), c["result"])
            for c in calls
        ],
    )
    conn.commit()


def save_trace(
    conn: sqlite3.Connection, agent: str, run_id: str, term: str, day: date, steps: list[dict]
) -> None:
    """steps: [{"kind": ..., "content": ...}, ...] in order (see agent_loop.trace_steps)."""
    now = datetime.now(UTC).isoformat()
    conn.executemany(
        "INSERT INTO agent_trace (agent, run_id, term, day, step, kind, content, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (agent, run_id, term, day.isoformat(), i, s["kind"], json.dumps(s["content"]), now)
            for i, s in enumerate(steps)
        ],
    )
    conn.commit()


def traces(conn: sqlite3.Connection, run_id: str | None = None) -> list[dict]:
    """Trace rows in order, content parsed; all of them, or one run."""
    sql, params = "SELECT * FROM agent_trace", []
    if run_id:
        sql, params = sql + " WHERE run_id = ?", [run_id]
    rows = conn.execute(sql + " ORDER BY id", params).fetchall()
    return [{**dict(r), "content": json.loads(r["content"])} for r in rows]


def save_checklist_run(
    conn: sqlite3.Connection,
    agent: str,
    term: str,
    day: date,
    checklist,  # checklists.Checklist (not imported here: db stays free of agent code)
    signals: dict,
    answers: dict,
    model: str,
) -> None:
    conn.execute(
        "INSERT INTO checklist_runs (agent, term, day, checklist_version, knobs_version, knobs,"
        " signals, answers, verdict, confidence, model, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            agent,
            term,
            day.isoformat(),
            checklist.version,
            checklist.knobs_version,
            json.dumps(checklist.knobs),
            json.dumps(signals),
            json.dumps(answers),
            answers["verdict"],
            answers["confidence"],
            model,
            datetime.now(UTC).isoformat(),
        ),
    )
    conn.commit()


def checklist_runs(conn: sqlite3.Connection, agent: str | None = None) -> list[dict]:
    sql, params = "SELECT * FROM checklist_runs", []
    if agent:
        sql, params = sql + " WHERE agent = ?", [agent]
    rows = conn.execute(sql + " ORDER BY id", params).fetchall()
    return [
        {**dict(r), **{k: json.loads(r[k]) for k in ("knobs", "signals", "answers")}} for r in rows
    ]


# --- Publications (what the website shows) ----------------------------------------------------


def save_publication(conn: sqlite3.Connection, day: date, term: str, snapshot: dict) -> None:
    conn.execute(
        "INSERT INTO publications (day, term, snapshot, created_at) VALUES (?, ?, ?, ?)"
        " ON CONFLICT (day, term) DO UPDATE SET snapshot = excluded.snapshot",
        (day.isoformat(), term, json.dumps(snapshot), datetime.now(UTC).isoformat()),
    )
    conn.commit()


def published(conn: sqlite3.Connection) -> list[dict]:
    """The latest snapshot of every published term, newest publication first."""
    rows = conn.execute(
        "SELECT day, term, snapshot FROM publications p"
        " WHERE id = (SELECT MAX(id) FROM publications WHERE term = p.term)"
        " ORDER BY day DESC, term"
    ).fetchall()
    return [{**json.loads(r["snapshot"]), "published_on": r["day"]} for r in rows]


def published_on(conn: sqlite3.Connection, day: date) -> list[dict]:
    rows = conn.execute(
        "SELECT term, snapshot FROM publications WHERE day = ? ORDER BY term", (day.isoformat(),)
    ).fetchall()
    return [{**json.loads(r["snapshot"]), "published_on": day.isoformat()} for r in rows]


def judged_terms(conn: sqlite3.Connection) -> list[dict]:
    """Terms the Investigator judged not_rising or too_early, with its latest reason."""
    rows = conn.execute(
        "SELECT t.term, t.status, t.first_seen, t.recheck_on, i.day, i.kind, i.reason,"
        " i.confidence FROM terms t JOIN investigations i ON i.term = t.term"
        " WHERE t.status IN ('not_rising', 'too_early')"
        " AND i.id = (SELECT MAX(id) FROM investigations WHERE term = t.term)"
        " ORDER BY i.day DESC, t.term"
    ).fetchall()
    return [dict(r) for r in rows]


# --- Lookups cache --------------------------------------------------------------------------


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


def log_web_search(
    conn: sqlite3.Connection, term: str, day: date, agent: str, query: str, outcome: str
) -> None:
    conn.execute(
        "INSERT INTO web_searches (term, day, agent, query, outcome, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (term, day.isoformat(), agent, query, outcome, datetime.now(UTC).isoformat()),
    )
    conn.commit()


def paid_web_searches(conn: sqlite3.Connection, term: str, day: date) -> int:
    """Paid web searches for `term` on `day`, by all agents together."""
    return conn.execute(
        "SELECT COUNT(*) FROM web_searches WHERE term = ? AND day = ? AND outcome = 'paid'",
        (term, day.isoformat()),
    ).fetchone()[0]


def refused_web_searches(conn: sqlite3.Connection, day: date) -> list[dict]:
    """Searches refused on `day` because the term's cap was reached (for review)."""
    rows = conn.execute(
        "SELECT term, agent, query FROM web_searches WHERE day = ? AND outcome = 'refused'"
        " ORDER BY id",
        (day.isoformat(),),
    ).fetchall()
    return [dict(r) for r in rows]


# --- Lifecycle Manager ------------------------------------------------------------------------


def add_to_watchlist(conn: sqlite3.Connection, term: str, day: date) -> bool:
    """Start watching a term (first check tomorrow). False if it was already on the list."""
    added = conn.execute(
        "INSERT OR IGNORE INTO watchlist (term, added_on, status, next_check_on)"
        " VALUES (?, ?, 'watching', ?)",
        (term, day.isoformat(), (day + timedelta(days=1)).isoformat()),
    ).rowcount
    conn.commit()
    return added == 1


def unwatched_rising(conn: sqlite3.Connection) -> list[str]:
    """Rising or published terms that never joined the watchlist (e.g. from before it)."""
    rows = conn.execute(
        "SELECT term FROM terms WHERE status IN ('rising', 'published')"
        " AND term NOT IN (SELECT term FROM watchlist) ORDER BY term"
    )
    return [r[0] for r in rows]


def due_watchlist(conn: sqlite3.Connection, day: date) -> list[str]:
    """Watched terms whose next check has come, longest waiting first."""
    rows = conn.execute(
        "SELECT term FROM watchlist WHERE status = 'watching' AND next_check_on <= ?"
        " ORDER BY next_check_on, term",
        (day.isoformat(),),
    )
    return [r[0] for r in rows]


def watch_row(conn: sqlite3.Connection, term: str) -> dict | None:
    row = conn.execute("SELECT * FROM watchlist WHERE term = ?", (term,)).fetchone()
    return dict(row) if row else None


def watchlist(conn: sqlite3.Connection) -> list[dict]:
    """Every term ever watched, with its latest check (watching first)."""
    rows = conn.execute(
        "SELECT w.*, c.verdict AS last_verdict, c.day AS last_check FROM watchlist w"
        " LEFT JOIN lifecycle_checks c ON c.id ="
        " (SELECT MAX(id) FROM lifecycle_checks WHERE term = w.term)"
        " ORDER BY w.status DESC, w.added_on, w.term"
    ).fetchall()
    return [dict(r) for r in rows]


def set_next_check(conn: sqlite3.Connection, term: str, day: date) -> None:
    conn.execute("UPDATE watchlist SET next_check_on = ? WHERE term = ?", (day.isoformat(), term))
    conn.commit()


def leave_watchlist(conn: sqlite3.Connection, term: str, outcome: str, day: date) -> None:
    conn.execute(
        "UPDATE watchlist SET status = 'left', outcome = ?, left_on = ?, next_check_on = NULL"
        " WHERE term = ?",
        (outcome, day.isoformat(), term),
    )
    conn.commit()


def save_lifecycle_check(conn: sqlite3.Connection, **row) -> None:
    nxt = row["next_check_on"]
    row = {**row, "day": row["day"].isoformat(), "signals": json.dumps(row["signals"]),
           "next_check_on": nxt.isoformat() if nxt else None}  # fmt: skip
    conn.execute(
        "INSERT INTO lifecycle_checks (term, day, verdict, reason, confidence, signals,"
        " next_check_on, tool_rounds, model, created_at) VALUES (:term, :day, :verdict,"
        " :reason, :confidence, :signals, :next_check_on, :tool_rounds, :model, :created_at)",
        row,
    )
    conn.commit()


def lifecycle_checks_for(conn: sqlite3.Connection, term: str) -> list[dict]:
    """Every lifecycle check of a term, oldest first."""
    rows = conn.execute(
        "SELECT * FROM lifecycle_checks WHERE term = ? ORDER BY id", (term,)
    ).fetchall()
    return [{**dict(r), "signals": json.loads(r["signals"])} for r in rows]


def investigations_for(conn: sqlite3.Connection, term: str) -> list[dict]:
    """Every investigation of a term, oldest first."""
    rows = conn.execute("SELECT * FROM investigations WHERE term = ? ORDER BY id", (term,))
    return [{**dict(r), "signals": json.loads(r["signals"])} for r in rows.fetchall()]


def publication_days(conn: sqlite3.Connection, term: str) -> list[str]:
    rows = conn.execute("SELECT DISTINCT day FROM publications WHERE term = ? ORDER BY day",
                        (term,))  # fmt: skip
    return [r[0] for r in rows]


def save_feedback(
    conn: sqlite3.Connection, term: str, day: date, kind: str, verdict: str, report: dict
) -> None:
    conn.execute(
        "INSERT INTO lifecycle_feedback (term, day, kind, verdict, report, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (term, day.isoformat(), kind, verdict, json.dumps(report),
         datetime.now(UTC).isoformat()),
    )  # fmt: skip
    conn.commit()


def feedback(conn: sqlite3.Connection, term: str | None = None) -> list[dict]:
    """The Improver's inbox, oldest first (optionally for one term)."""
    sql, params = "SELECT * FROM lifecycle_feedback", ()
    if term is not None:
        sql, params = sql + " WHERE term = ?", (term,)
    rows = conn.execute(sql + " ORDER BY id", params).fetchall()
    return [{**dict(r), "report": json.loads(r["report"])} for r in rows]
