"""The Investigator's tools, built fresh for each term. They answer: is it rising slang?

Every tool returns numbers measured by code (plus a few sample posts). There are no
thresholds here: the agent weighs the numbers and decides. The numbers are also kept in
`signals` (no author handles), saved with the verdict and shown on the website.

The LLM sees each tool's name, docstring and arguments, and decides which to call. It can
ask for several in one turn; LangGraph's ToolNode then runs them in parallel threads. They
share one DB connection, which two threads must not use at once, so every DB access (the
budget guards log each call) holds `lock`. Lookups take the same lock themselves, only
around their DB access, so network calls still run in parallel.
"""

import threading
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from langchain_core.tools import BaseTool, tool

from slangking.budget import BudgetGuard
from slangking.lookups import Lookups
from slangking.sources.base import Post

COMMUNITY = "investigator"  # how its reads show up in api_usage
NEW_ACCOUNT_DAYS = 30  # "new account" in the stats (a description, not a decision rule)


@dataclass
class Probe:
    """What one investigation has used and found so far."""

    posts_left: int  # sampling budget (account_history, question samples, replies)
    web_searches_left: int = 1
    seen: dict[str, Post] = field(default_factory=dict)  # "platform:id" -> post (for replies)
    signals: dict = field(default_factory=dict)  # tool name -> numbers (public, no handles)


def make_tools(
    x: BudgetGuard,
    bluesky: BudgetGuard,
    lookups: Lookups,
    day: date,
    probe: Probe,
    max_days: int,
    lock: threading.Lock,
) -> list[BaseTool]:
    guards = {"x": x, "bluesky": bluesky}

    def window(days: int) -> list[date]:
        days = max(1, min(days, max_days))
        return [day - timedelta(days=i) for i in range(days - 1, -1, -1)]  # oldest first

    @tool
    def post_history(term: str, days: int = 14) -> str:
        """How often the term was used per day on X and Bluesky over the last `days` days
        (all posts, from the platforms' count endpoints). Shows frequency and whether use
        is increasing. Free."""
        dates = window(days)
        with lock:
            counts = {
                name: g.count_term(term, dates[0], day, day, COMMUNITY)
                for name, g in guards.items()
            }
        rows = [
            {"day": d.isoformat(), "x": counts["x"][d.isoformat()],
             "bluesky": counts["bluesky"][d.isoformat()]}
            for d in dates
        ]  # fmt: skip
        with lock:
            probe.signals["posts_per_day"] = rows
        totals = [r["x"] + r["bluesky"] for r in rows]
        first = next((r["day"] for r, t in zip(rows, totals, strict=True) if t), None)
        if first == rows[0]["day"]:
            first = f"already in use on {first}, the first day of this window"
        lines = [f"Posts per day using '{term}' (X / Bluesky):"]
        lines += [f"{r['day']}: {r['x']} / {r['bluesky']}" for r in rows]
        lines.append(
            f"Total {sum(totals)}. Last 3 days: {sum(totals[-3:])}; the 3 days before: "
            f"{sum(totals[-6:-3])}. First day with any use: {first or 'none in this window'}."
        )
        return "\n".join(lines)

    @tool
    def question_history(term: str, days: int = 14) -> str:
        """How many posts per day ask what the term means ("what does X mean", "why is
        everyone saying X"), on X and Bluesky, plus up to 3 of today's questions. Free
        counts; the samples use post budget."""
        dates = window(days)
        with lock:
            counts = {
                name: g.count_term(term, dates[0], day, day, COMMUNITY, questions=True)
                for name, g in guards.items()
            }
            sample = x.search_term(term, min(3, probe.posts_left), day, COMMUNITY, True)
            _remember(probe, sample)
        rows = [
            {"day": d.isoformat(), "count": counts["x"][d.isoformat()]
             + counts["bluesky"][d.isoformat()]}
            for d in dates
        ]  # fmt: skip
        with lock:
            probe.signals["questions_per_day"] = rows
        lines = [f"Posts asking what '{term}' means, per day (X + Bluesky):"]
        lines += [f"{r['day']}: {r['count']}" for r in rows]
        lines += ["Today's questions:"] + [_line(p) for p in sample]
        lines.append(f"budget left: {probe.posts_left} posts")
        return "\n".join(lines)

    @tool
    def account_history(term: str, days: int = 7, per_day: int = 3) -> str:
        """Who uses the term, day by day: samples up to `per_day` posts per day per
        platform and counts distinct accounts, accounts new to the term, how much the
        top accounts write, brand-new accounts and repeated identical texts (spam).
        Returns a few sample posts with ids for get_replies. Uses post budget."""
        posts: list[tuple[str, Post]] = []  # (day, post)
        with lock:
            for d in window(days):
                for g in guards.values():
                    limit = min(per_day, probe.posts_left)
                    if limit <= 0:
                        break
                    found = g.search_term(term, limit, d, COMMUNITY)
                    _remember(probe, found)
                    posts += [(d.isoformat(), p) for p in found]
        stats = account_stats(posts, day)
        with lock:
            probe.signals["accounts"] = stats
        if not posts:
            return f"No posts found for '{term}'. budget left: {probe.posts_left} posts"
        lines = [f"Accounts using '{term}' per day (sampled posts / accounts / new to term):"]
        lines += [
            f"{r['day']}: {r['sampled']} / {r['accounts']} / {r['new']}" for r in stats["days"]
        ]
        lines.append(
            f"Overall: {stats['posts']} posts from {stats['accounts']} accounts; top account "
            f"wrote {stats['top_account_share']:.0%}, top 3 wrote {stats['top3_share']:.0%}; "
            f"{stats['new_account_share']:.0%} of posts from accounts under "
            f"{NEW_ACCOUNT_DAYS} days old; {stats['distinct_text_share']:.0%} of texts are "
            "distinct."
        )
        lines += ["Latest posts:"] + [_line(p) for _, p in posts[-4:]]
        lines.append(f"budget left: {probe.posts_left} posts")
        return "\n".join(lines)

    @tool
    def get_replies(post_id: str) -> str:
        """Replies to one post (an id like 'x:abc123' from earlier results): how people
        react (confused, adopting it, "this is just X"). Uses post budget."""
        post = probe.seen.get(post_id)
        if post is None:
            return f"Unknown post id '{post_id}'. Use an id from earlier results."
        with lock:
            replies = guards[post.platform].replies(
                post.id, post.text, min(10, probe.posts_left), day, COMMUNITY
            )
            probe.posts_left -= len(replies)
        lines = [f"{len(replies)} replies:"] + [f"- {r.text}" for r in replies]
        return "\n".join(lines + [f"budget left: {probe.posts_left} posts"])

    @tool
    def web_search(term: str) -> str:
        """Web pages (dictionaries, explainers, news) that explain the term, with what each
        says and its date. Many pages = already mainstream. Paid: at most once."""
        with lock:
            if probe.web_searches_left <= 0:
                return "No web searches left."
            probe.web_searches_left -= 1
        result = lookups.web(term, day)  # takes the lock itself, around its DB access
        pages = [p.model_dump() for p in result.pages]
        with lock:
            probe.signals["web_pages"] = pages
        dates = sorted(p["date"] for p in pages if p["date"])
        lines = [f"{len(pages)} pages ({result.note}). Earliest: {dates[0] if dates else '-'}"]
        lines += [f"- {p['date']} {p['url']} | {p['title']} | says: {p['says']}" for p in pages]
        return "\n".join(lines)

    @tool
    def reference_lookup(term: str) -> str:
        """Is the term already established? Wikipedia/Wikidata entries (a word, product,
        company, person or model name) and the number of AI papers (arXiv) using it. Free."""
        entries, _ = lookups.entity(term, day)
        papers, _ = lookups.arxiv(term, day)
        with lock:
            probe.signals["reference"] = {"entries": entries[:5], "papers": papers["total"]}
        lines = [f"{len(entries)} Wikipedia/Wikidata entries:"]
        lines += [f"- {e['label']}: {e['description']}" for e in entries[:5]]
        lines.append(f"{papers['total']} arXiv papers mention it.")
        lines += [f"- {p['title']}" for p in papers["papers"][:3]]
        return "\n".join(lines)

    return [post_history, question_history, account_history, get_replies, web_search,
            reference_lookup]  # fmt: skip


def account_stats(posts: list[tuple[str, Post]], today: date) -> dict:
    """Spread numbers from sampled posts. Counts only: no handles leave this function."""
    by_day: dict[str, list[Post]] = {}
    for d, p in posts:
        by_day.setdefault(d, []).append(p)
    seen_before: set[str] = set()
    days = []
    for d in sorted(by_day):
        authors = {p.author_handle for p in by_day[d]}
        days.append({"day": d, "sampled": len(by_day[d]), "accounts": len(authors),
                     "new": len(authors - seen_before)})  # fmt: skip
        seen_before |= authors
    all_posts = [p for _, p in posts]
    n = len(all_posts) or 1
    top = Counter(p.author_handle for p in all_posts).most_common(3)
    young = sum((today - p.author_created_at.date()).days < NEW_ACCOUNT_DAYS for p in all_posts)
    return {
        "days": days,
        "posts": len(all_posts),
        "accounts": len(seen_before),
        "top_account_share": round(top[0][1] / n, 2) if top else 0.0,
        "top3_share": round(sum(c for _, c in top) / n, 2),
        "new_account_share": round(young / n, 2),
        "distinct_text_share": round(len({p.text for p in all_posts}) / n, 2),
    }


def _remember(probe: Probe, posts: list[Post]) -> None:
    for p in posts:
        probe.seen[f"{p.platform}:{p.id}"] = p
    probe.posts_left -= len(posts)


def _line(p: Post) -> str:
    return f"[{p.platform}:{p.id}] @{p.author_handle}: {p.text}"
