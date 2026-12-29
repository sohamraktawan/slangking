"""The Decoder's tools, built fresh for each term. They answer: what does it mean?

All tools share one Evidence tracker: the term's post budget and every post read so far
(the Decoder picks its examples from these, by id). Same locking rule as the
Investigator's tools: every DB access holds `lock`; lookups lock around their own DB access.
"""

import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from langchain_core.tools import BaseTool, tool

from slangking import db
from slangking.budget import BudgetGuard
from slangking.investigator_tools import LIMIT_REACHED
from slangking.lookups import Lookups
from slangking.prompts import quote_post
from slangking.sources.base import Post, is_question, post_key

COMMUNITY = "decoder"  # how its reads show up in api_usage and posts
MAX_PER_CALL = 10  # posts per search, so searches leave budget for replies and accounts
SCAN_LIMIT = 300  # stored posts scanned per search before filtering by kind


@dataclass
class Evidence:
    posts_left: int  # the term's reading budget
    term: str = ""  # the term being decoded (web searches are capped per term)
    seen: dict[str, dict] = field(default_factory=dict)  # "platform:id" -> post dict
    fetched: dict[str, Post] = field(default_factory=dict)  # posts not yet in our database
    web_urls: set[str] = field(default_factory=set)  # URLs web_search really returned
    handles: set[str] = field(default_factory=set)  # authors seen (kept out of public text)

    def add(self, posts: list[dict]) -> tuple[list[dict], int]:
        """Record new posts (within budget). Returns (new posts, how many were already seen)."""
        new = [p for p in posts if key(p) not in self.seen][: max(0, self.posts_left)]
        for p in new:
            self.seen[key(p)] = p
            self.handles.add(p["author_handle"].removesuffix(".bsky.social"))
        self.posts_left -= len(new)
        return new, len(posts) - len(new)


def make_tools(
    conn: sqlite3.Connection,
    x: BudgetGuard,
    bluesky: BudgetGuard,
    lookups: Lookups,
    evidence: Evidence,
    day: date,
    lock: threading.Lock,
) -> list[BaseTool]:
    guards = {"x": x, "bluesky": bluesky}

    @tool
    def search_posts(
        term: str,
        platform: Literal["x", "bluesky", "stored"] = "x",
        kind: Literal["usage", "questions"] = "usage",
        days_ago: int = 0,
    ) -> str:
        """Posts that contain the term. platform: "x" or "bluesky" (live search of one day,
        `days_ago` days back) or "stored" (posts we already collected, all days).
        kind="usage": posts that use the term (best for the meaning); kind="questions":
        posts asking what it means. Returns posts you haven't seen yet. Uses post budget."""
        with lock:
            limit = min(MAX_PER_CALL, evidence.posts_left)
            if platform == "stored":
                want = kind == "questions"
                posts = [
                    p
                    for p in db.search_posts_text(conn, term, day, SCAN_LIMIT)
                    if is_question(p["text"]) == want and key(p) not in evidence.seen
                ][:limit]
            else:
                when = day - timedelta(days=max(0, days_ago))
                found = guards[platform].search_term(
                    term, limit, when, COMMUNITY, questions=kind == "questions"
                )
                posts = [post_dict(p, when) for p in found]
                evidence.fetched.update({post_key(p.platform, p.id): p for p in found})
            return report_posts(evidence, posts)

    @tool
    def get_replies(post_id: str) -> str:
        """Replies to one post, using an id like 'x:abc123' from earlier results. Replies
        often explain a term. Uses post budget."""
        with lock:
            post = evidence.seen.get(post_id)
            if post is None:
                return f"Unknown post id '{post_id}'. Use an id from earlier results."
            limit = min(MAX_PER_CALL, evidence.posts_left)
            replies = guards[post["platform"]].replies(post["id"], post["text"], limit, day,
                                                       COMMUNITY)  # fmt: skip
            evidence.fetched.update({post_key(p.platform, p.id): p for p in replies})
            return report_posts(evidence, [post_dict(p, day) for p in replies])

    @tool
    def get_account(post_id: str) -> str:
        """Who wrote a post (an id from earlier results): their bio, followers, account age
        and 3 recent posts. Shows who uses the term and in what context. Uses 3 posts of
        budget."""
        with lock:
            post = evidence.seen.get(post_id)
            if post is None:
                return f"Unknown post id '{post_id}'. Use an id from earlier results."
            guard = guards[post["platform"]]
            account = guard.user_profile(post["author_handle"], day, COMMUNITY)
            recent = guard.user_posts(post["author_handle"], min(3, evidence.posts_left), day,
                                      COMMUNITY)  # fmt: skip
            evidence.posts_left -= len(recent)
        age = (day - account.created_at.date()).days
        lines = [
            f"@{account.handle}: bio {quote_post(account.bio)}; {account.followers} followers; "
            f"account {age} days old. Recent posts:"
        ]
        lines += [f"- {quote_post(p.text)}" for p in recent]
        return "\n".join(lines + [f"budget left: {evidence.posts_left} posts"])

    return [search_posts, get_replies, get_account, web_search_tool(lookups, evidence, day, lock)]


def web_search_tool(
    lookups: Lookups, evidence: Evidence, day: date, lock: threading.Lock
) -> BaseTool:
    """The Decoder's web search. Not tied to a platform: both tool sets use it."""

    @tool
    def web_search(term: str) -> str:
        """Web pages that explain the term, with what each says and its date. Free if the
        Investigator already searched the same words (cached); else paid, a few per term,
        shared with the Investigator."""
        result = lookups.capped_web(evidence.term or term, term, day, "decoder")
        if result is None:
            return LIMIT_REACHED
        with lock:
            evidence.web_urls |= {p.url for p in result.pages}
        lines = [f"{len(result.pages)} pages ({result.note}):"]
        lines += [
            f"- {p.date} {p.url} | {quote_post(p.title)} | says: {quote_post(p.says)}"
            for p in result.pages
        ]
        return "\n".join(lines)

    return web_search


def report_posts(evidence: Evidence, posts: list[dict]) -> str:
    """Format tool results for the LLM: compact lines plus the remaining budget."""
    new, repeats = evidence.add(posts)
    lines = [f"{len(new)} new posts" + (f" ({repeats} already seen)" if repeats else "") + ":"]
    lines += [
        f"[{key(p)}] @{p['author_handle']} ({p['collected_on']}): {quote_post(p['text'])}"
        for p in new
    ]
    lines.append(f"budget left: {evidence.posts_left} posts")
    return "\n".join(lines)


def key(post: dict) -> str:
    return post_key(post["platform"], post["id"])


def post_dict(p: Post, day: date) -> dict:
    return {
        "platform": p.platform,
        "id": p.id,
        "author_handle": p.author_handle,
        "text": p.text,
        "collected_on": day.isoformat(),
    }
