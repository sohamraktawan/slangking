"""The Skeptic's tools: different from the Investigator's on purpose, so it brings
independent evidence. Stats are computed by plain code from stored posts and returned as
numbers only, never author handles.
"""

import sqlite3
import threading
from collections import Counter
from datetime import date, datetime, timedelta

from langchain_core.tools import BaseTool, tool

from slangking import db
from slangking.budget import BudgetGuard
from slangking.investigator_tools import (
    COMMUNITY,
    Evidence,
    is_question,
    post_dict,
    report_posts,
)
from slangking.mainstream import MainstreamChecker, checked_lookup

NEW_ACCOUNT_DAYS = 30
USAGE_DAYS = 14
BLUESKY_LIMIT = 10


def make_skeptic_tools(
    conn: sqlite3.Connection,
    bluesky: BudgetGuard,
    evidence: Evidence,
    day: date,
    checker: MainstreamChecker,
    cache_days: int,
) -> list[BaseTool]:
    lock = threading.Lock()  # ToolNode may run tools in parallel threads (see investigator_tools)
    looked_up: dict[str, str] = {}  # at most one paid mainstream lookup per term per review

    @tool
    def get_author_info(term: str) -> str:
        """Who uses the term? Number of different accounts, share of uses by the top
        account, share of brand-new accounts, share of identical texts. Free."""
        with lock:
            return author_stats(db.term_author_stats(conn, term, day), term)

    @tool
    def count_usage(term: str) -> str:
        """Is it growing? Posts using the term per day over the last 14 days, next to
        how many posts we collected that day. Free."""
        with lock:
            return usage_by_day(conn, term, day)

    @tool
    def search_bluesky(term: str) -> str:
        """Is it spreading to other platforms? Today's Bluesky posts containing the term.
        Uses post budget."""
        with lock:
            limit = min(BLUESKY_LIMIT, evidence.posts_left)
            posts = bluesky.search_term(term, limit, day, COMMUNITY)
            db.save_posts(conn, posts, day, COMMUNITY, f"term:{term}")
            return report_posts(evidence, [post_dict(p, day) for p in posts])

    @tool
    def check_mainstream(term: str) -> str:
        """Is the term already mainstream: a dictionary entry or a news explainer? Costs
        money, so call it only after the free checks; once per term."""
        with lock:
            key = term.lower()
            if key not in looked_up:
                r = checked_lookup(conn, checker, key, day, cache_days)
                looked_up[key] = (
                    f"mainstream: {'yes' if r.mainstream else 'no'}. {r.summary}"
                    + (f" Earliest: {r.earliest_date}." if r.earliest_date else "")
                    + (f" Sources: {', '.join(r.sources[:3])}" if r.sources else "")
                )
            return looked_up[key]

    return [get_author_info, count_usage, search_bluesky, check_mainstream]


def author_stats(posts: list[dict], term: str) -> str:
    uses = [p for p in posts if not is_question(p["text"])]
    questions = len(posts) - len(uses)
    if not uses:
        return f"No stored posts use '{term}' ({questions} posts ask about it)."
    authors = Counter(p["author_handle"] for p in uses)
    top_share = authors.most_common(1)[0][1] / len(uses)
    new = sum(
        1
        for p in uses
        if datetime.fromisoformat(p["created_at"]) - datetime.fromisoformat(p["author_created_at"])
        < timedelta(days=NEW_ACCOUNT_DAYS)
    )
    texts = Counter(p["text"] for p in uses)
    copies = sum(n for n in texts.values() if n > 1)
    return (
        f"{len(uses)} posts use the term (plus {questions} asking about it); "
        f"{len(authors)} different accounts; the top account wrote {top_share:.0%} of uses; "
        f"{new / len(uses):.0%} of uses are from accounts under {NEW_ACCOUNT_DAYS} days old; "
        f"{copies / len(uses):.0%} of uses are exact copies of another post."
    )


def usage_by_day(conn: sqlite3.Connection, term: str, day: date) -> str:
    since = day - timedelta(days=USAGE_DAYS - 1)
    sample = db.posts_per_day(conn, since, day)
    per_day = Counter()
    for p in db.term_author_stats(conn, term, day):
        if p["collected_on"] >= since.isoformat() and not is_question(p["text"]):
            per_day[p["collected_on"]] += 1
    lines = [f"Uses of '{term}' per day (of ~N posts collected that day):"]
    for i in range(USAGE_DAYS):
        d = (since + timedelta(days=i)).isoformat()
        if d in sample:
            lines.append(f"{d}: {per_day[d]} of {sample[d]}")
    return (
        "\n".join(lines) if len(lines) > 1 else f"No collected posts in the last {USAGE_DAYS} days."
    )
