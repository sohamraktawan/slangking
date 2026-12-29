"""The agents' tools for real Bluesky. Used instead of the mock-world tools when
BLUESKY_SOURCE=live (see investigator.py and decoder.py).

Same tool names as the mock tools, so the checklists (SIGNAL_SOURCES), prompts and answer
schemas don't change. What differs is how the numbers are made:

- Bluesky has no counts endpoint. A "day scan" reads up to count_cap posts containing the
  term on one day (BudgetGuard.term_scan). Counts, question counts and account stats all
  come from the same scans, which the source caches: one search per term and day.
- Scans are free and never shown to the LLM whole, so they don't use the agent's post
  budget. That budget only limits posts the agent reads (samples, replies, searches).
- Ids are shown short ('bluesky:3lxyz...', see post_key); the seen dicts keep full posts.

Same locking rule as the other tool files: every DB access (each logged call) holds `lock`.
"""

import sqlite3
import threading
from datetime import date, timedelta
from typing import Literal

from langchain_core.tools import BaseTool, tool

from slangking import db
from slangking.budget import BudgetGuard
from slangking.decoder_tools import (
    MAX_PER_CALL,
    SCAN_LIMIT,
    Evidence,
    key,
    post_dict,
    report_posts,
    web_search_tool,
)
from slangking.investigator_tools import (
    WEEK,
    Probe,
    _line,
    _remember,
    account_stats,
    growth_ratio,
    lookup_tools,
    weekly_sums,
)
from slangking.lookups import Lookups
from slangking.prompts import quote_post
from slangking.sources.base import Post, is_question, post_key


def investigator_tools(
    conn: sqlite3.Connection,
    bluesky: BudgetGuard,
    lookups: Lookups,
    day: date,
    probe: Probe,
    max_days: int,
    lock: threading.Lock,
) -> list[BaseTool]:
    community = "investigator"
    cap = bluesky.source.count_cap

    def scan(term: str, days: int) -> dict[str, list[Post]]:
        """{"YYYY-MM-DD": posts with the term}, oldest day first, ending today."""
        days = max(1, min(days, max_days))
        with lock:
            return bluesky.term_scan(term, day - timedelta(days=days - 1), day, day, community)

    def capped_note(scans: dict[str, list[Post]]) -> list[str]:
        full = sum(len(posts) >= cap for posts in scans.values())
        if not full:
            return []
        return [
            f"Note: the scan reads at most {cap} posts per day; {full} day(s) hit that cap, so "
            "true use (and questions, accounts) is higher there: a flat top is not flat use."
        ]

    @tool
    def post_history(term: str, days: int = 28) -> str:
        """How often the term was used per day on Bluesky over the last `days` days, and by
        how many different accounts, plus the signals weekly_mentions, growth_ratio and
        active_days. Shows frequency and whether use is increasing. Counted by searching
        each day (up to a cap per day, noted if reached). Free."""
        scans = scan(term, days)
        rows = [
            {"day": d, "x": 0, "bluesky": len(posts)} for d, posts in scans.items()
        ]  # x: 0 keeps the website's shape; X is not read
        totals = [r["bluesky"] for r in rows]
        authors = [len({p.author_handle for p in posts}) for posts in scans.values()]
        weekly, growth = weekly_sums(totals), growth_ratio(totals)
        active = sum(t > 0 for t in totals)
        with lock:
            probe.signals["posts_per_day"] = rows
            probe.signals["weekly_mentions"] = weekly
            probe.signals["growth_ratio"] = growth
            probe.signals["active_days"] = active
        first = next((r["day"] for r, t in zip(rows, totals, strict=True) if t), None)
        if first == rows[0]["day"]:
            first = f"already in use on {first}, the first day of this window"
        lines = [f"Bluesky posts using '{term}' per day (posts / accounts):"]
        lines += [f"{r['day']}: {t} / {a}" for r, t, a in zip(rows, totals, authors, strict=True)]
        lines.append(
            f"Total {sum(totals)}. Last 3 days: {sum(totals[-3:])}; the 3 days before: "
            f"{sum(totals[-6:-3])}. First day with any use: {first or 'none in this window'}."
        )
        lines.append(f"weekly_mentions (7-day sums, oldest first, last = this week): {weekly}")
        lines.append(f"growth_ratio (last 7 days vs the 7 days before, +1 smoothing): {growth}")
        lines.append(f"active_days: {active} of {len(rows)}")
        return "\n".join(lines + capped_note(scans))

    @tool
    def question_history(term: str, days: int = 28) -> str:
        """How many Bluesky posts per day ask what the term means ("what does X mean",
        "why is everyone saying X"), the signal question_post_count (this week), plus up
        to 3 recent questions with ids for get_replies. Free counts; samples use post budget."""
        scans = scan(term, days)
        rows = [
            {"day": d, "count": sum(is_question(p.text) for p in posts)}
            for d, posts in scans.items()
        ]
        this_week = sum(r["count"] for r in rows[-WEEK:])
        with lock:
            sample = _newest(scans, min(3, probe.posts_left), questions=True)
            _remember(probe, sample)
            probe.signals["questions_per_day"] = rows
            probe.signals["question_post_count"] = this_week
        lines = [f"Bluesky posts asking what '{term}' means, per day:"]
        lines += [f"{r['day']}: {r['count']}" for r in rows]
        lines.append(f"question_post_count (last 7 days): {this_week}")
        lines += ["Recent questions:"] + [_line(p) for p in sample]
        lines.append(f"budget left: {probe.posts_left} posts")
        return "\n".join(lines + capped_note(scans))

    @tool
    def account_history(term: str, days: int = 14) -> str:
        """Who uses the term on Bluesky, day by day, from every scanned post (not a sample):
        distinct accounts, accounts new to the term, how much the top accounts write,
        brand-new accounts and repeated identical texts (spam). Returns the signals
        new_accounts_this_week and top_account_share, and 4 recent posts with ids for
        get_replies. Free; the 4 posts use post budget."""
        scans = scan(term, days)
        posts = [(d, p) for d, ps in scans.items() for p in ps]
        week_start = (day - timedelta(days=WEEK - 1)).isoformat()
        with lock:  # accounts we saw using it before this week in our stored posts
            earlier = db.authors_using(conn, term, before=week_start)
        stats = account_stats(posts, day, week_start, earlier)
        with lock:
            probe.signals["accounts"] = stats
            probe.signals["new_accounts_this_week"] = stats["new_accounts_this_week"]
            probe.signals["top_account_share"] = stats["top_account_share"]
            latest = _newest(scans, min(4, probe.posts_left))
            _remember(probe, latest)
        if not posts:
            return f"No Bluesky posts found for '{term}'. budget left: {probe.posts_left} posts"
        lines = [f"Accounts using '{term}' per day (posts / accounts / new to term):"]
        lines += [
            f"{r['day']}: {r['sampled']} / {r['accounts']} / {r['new']}" for r in stats["days"]
        ]
        lines.append(
            f"Overall: {stats['posts']} posts from {stats['accounts']} accounts; "
            f"new_accounts_this_week: {stats['new_accounts_this_week']}; top_account_share: "
            f"{stats['top_account_share']:.2f}; top 3 wrote {stats['top3_share']:.0%}; "
            f"{stats['new_account_share']:.0%} of posts from accounts under 30 days old; "
            f"{stats['distinct_text_share']:.0%} of texts are distinct."
        )
        lines += ["Latest posts:"] + [_line(p) for p in latest]
        lines.append(f"budget left: {probe.posts_left} posts")
        return "\n".join(lines + capped_note(scans))

    @tool
    def get_replies(post_id: str) -> str:
        """Replies to one Bluesky post (an id like 'bluesky:3lxyz...' from earlier results):
        how people react (confused, adopting it, "this is just X"). Uses post budget."""
        post = probe.seen.get(post_id)
        if post is None:
            return f"Unknown post id '{post_id}'. Use an id from earlier results."
        with lock:
            replies = bluesky.replies(post.id, post.text, min(10, probe.posts_left), day, community)
            probe.posts_left -= len(replies)
        lines = [f"{len(replies)} replies:"] + [f"- {quote_post(r.text)}" for r in replies]
        return "\n".join(lines + [f"budget left: {probe.posts_left} posts"])

    return [post_history, question_history, account_history, get_replies] + lookup_tools(
        lookups, day, probe, lock
    )


def decoder_tools(
    conn: sqlite3.Connection,
    bluesky: BudgetGuard,
    lookups: Lookups,
    evidence: Evidence,
    day: date,
    lock: threading.Lock,
) -> list[BaseTool]:
    community = "decoder"

    @tool
    def search_posts(
        term: str,
        where: Literal["bluesky", "stored"] = "bluesky",
        kind: Literal["usage", "questions"] = "usage",
        days_ago: int = 0,
    ) -> str:
        """Posts that contain the term. where="bluesky": all of Bluesky on one day,
        `days_ago` days back; where="stored": posts from the accounts we follow, all days.
        kind="usage": posts that use the term (best for the meaning); kind="questions":
        posts asking what it means. Returns posts you haven't seen yet. Uses post budget."""
        want = kind == "questions"
        with lock:
            limit = min(MAX_PER_CALL, evidence.posts_left)
            if where == "stored":
                posts = [
                    p
                    for p in db.search_posts_text(conn, term, day, SCAN_LIMIT)
                    if is_question(p["text"]) == want and key(p) not in evidence.seen
                ][:limit]
            else:
                when = day - timedelta(days=max(0, days_ago))
                found = bluesky.term_scan(term, when, when, day, community)[when.isoformat()]
                unseen = [p for p in found if post_key(p.platform, p.id) not in evidence.seen]
                found = [p for p in unseen if is_question(p.text) == want][:limit]
                posts = [post_dict(p, when) for p in found]
                evidence.fetched.update({post_key(p.platform, p.id): p for p in found})
            return report_posts(evidence, posts)

    @tool
    def get_replies(post_id: str) -> str:
        """Replies to one post, using an id like 'bluesky:3lxyz...' from earlier results.
        Replies often explain a term. Uses post budget."""
        with lock:
            post = evidence.seen.get(post_id)
            if post is None:
                return f"Unknown post id '{post_id}'. Use an id from earlier results."
            limit = min(MAX_PER_CALL, evidence.posts_left)
            replies = bluesky.replies(post["id"], post["text"], limit, day, community)
            evidence.fetched.update({post_key(p.platform, p.id): p for p in replies})
            return report_posts(evidence, [post_dict(p, day) for p in replies])

    @tool
    def get_account(post_id: str) -> str:
        """Who wrote a post (an id from earlier results): their Bluesky bio, followers,
        account age and 3 latest posts. Shows who uses the term and in what context. Uses
        3 posts of budget."""
        with lock:
            post = evidence.seen.get(post_id)
            if post is None:
                return f"Unknown post id '{post_id}'. Use an id from earlier results."
            account = bluesky.user_profile(post["author_handle"], day, community)
            recent = bluesky.recent_posts(
                post["author_handle"], min(3, evidence.posts_left), day, community
            )
            evidence.posts_left -= len(recent)
        age = (day - account.created_at.date()).days
        lines = [
            f"@{account.handle}: bio {quote_post(account.bio)}; {account.followers} followers; "
            f"account {age} days old. Latest posts:"
        ]
        lines += [f"- {quote_post(p.text)}" for p in recent]
        return "\n".join(lines + [f"budget left: {evidence.posts_left} posts"])

    return [search_posts, get_replies, get_account, web_search_tool(lookups, evidence, day, lock)]


def _newest(scans: dict[str, list[Post]], n: int, questions: bool = False) -> list[Post]:
    """The n newest scanned posts (days are oldest first; each day's posts newest first)."""
    newest = [p for d in reversed(scans) for p in scans[d] if not questions or is_question(p.text)]
    return newest[: max(0, n)]
