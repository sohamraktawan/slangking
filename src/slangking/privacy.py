"""Privacy: deleting the raw personal data we collected (GDPR data minimisation).

Raw posts are personal data: who wrote what, and their account ids. We keep them only while
testing. `purge_raw` deletes them, and everything that copies them, from the database:

- posts and term_posts (texts, handles, account ids, post ids)
- agent_trace, agent_tool_calls, checklist_runs (agent transcripts quote posts and handles)
- the account handles in api_usage queries (the counts and costs stay)
- the example post ids in decodings (they contain account ids)

What stays has no personal data: terms and verdicts (their texts are scrubbed of handles),
published snapshots (scrubbed), numbers (signals, usage, costs), safety verdicts and web
lookups. VACUUM then rewrites the file, so deleted rows are really gone from disk.
"""

import re
import sqlite3

from slangking.safety import public_text

# Deleted in this order: term_posts points at posts (foreign key).
COPIES = ("term_posts", "posts", "agent_trace", "agent_tool_calls", "checklist_runs")
NO_WORDS = re.compile(r"(?!)")  # matches nothing: here we only scrub handles


def raw_data_counts(conn: sqlite3.Connection) -> dict[str, int]:
    """How many rows the purge would delete or clean, per table."""
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in COPIES}  # noqa: S608
    counts["api_usage queries"] = conn.execute(
        "SELECT COUNT(*) FROM api_usage WHERE query != ''"
    ).fetchone()[0]
    counts["decoding example ids"] = conn.execute(
        "SELECT COUNT(*) FROM decodings WHERE example_posts != '[]'"
    ).fetchone()[0]
    return counts


def purge_raw(conn: sqlite3.Connection) -> dict[str, int]:
    """Delete all raw personal data (see the module docstring). Returns what was removed."""
    counts = raw_data_counts(conn)
    # Scrub handles from the term texts we keep, while we still know the handles.
    handles = {r[0] for r in conn.execute("SELECT DISTINCT author_handle FROM posts")}
    handles |= {h.removesuffix(".bsky.social") for h in handles}
    for term, scout_reason, status_reason in conn.execute(
        "SELECT term, scout_reason, status_reason FROM terms"
    ).fetchall():
        conn.execute(
            "UPDATE terms SET scout_reason = ?, status_reason = ? WHERE term = ?",
            (public_text(scout_reason, handles, NO_WORDS),
             public_text(status_reason, handles, NO_WORDS), term),
        )  # fmt: skip
    for table in COPIES:
        conn.execute(f"DELETE FROM {table}")  # noqa: S608 (fixed table names)
    conn.execute("UPDATE api_usage SET query = ''")
    conn.execute("UPDATE decodings SET example_posts = '[]'")
    conn.commit()
    conn.execute("VACUUM")  # rewrite the file: deleted rows leave no trace on disk
    return counts
