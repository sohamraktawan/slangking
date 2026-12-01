"""The Investigator's tools, built fresh for each term.

The LLM sees each tool's name, docstring and arguments, and decides which to call.
All tools share one Evidence tracker: the term's post budget and every post seen so far.
"""

import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from langchain_core.tools import BaseTool, tool

from slangking import db
from slangking.budget import BudgetGuard
from slangking.sources.base import Post

MAX_PER_CALL = 15  # posts per search, so one call can't eat the whole budget
COMMUNITY = "investigator"  # how the Investigator's reads show up in api_usage / posts
SCAN_LIMIT = 300  # stored posts scanned per search before filtering by kind

# Phrases that mark a post as *asking about* a term rather than *using* it.
QUESTION_PHRASES = (
    "what does",
    "what's a",
    "what is a",
    "meaning of",
    "why is everyone saying",
    "who started saying",
)


def is_question(text: str) -> bool:
    """'what does "context goblin" mean?' -> True; 'I'm a context goblin' -> False."""
    text = text.lower()
    return any(phrase in text for phrase in QUESTION_PHRASES)


@dataclass
class Evidence:
    posts_left: int  # the term's reading budget
    seen: dict[str, dict] = field(default_factory=dict)  # "platform:id" -> post

    def add(self, posts: list[dict]) -> tuple[list[dict], int]:
        """Record new posts (within budget). Returns (new posts, how many were already seen)."""
        new = [p for p in posts if _key(p) not in self.seen]
        new = new[: self.posts_left]
        for p in new:
            self.seen[_key(p)] = p
        self.posts_left -= len(new)
        return new, len(posts) - len(new)


def make_tools(
    conn: sqlite3.Connection, bluesky: BudgetGuard, evidence: Evidence, day: date
) -> list[BaseTool]:
    # The LLM can ask for several tools in one turn, and ToolNode then runs them in
    # parallel threads. They share one DB connection and one Evidence tracker, which
    # must not be used by two threads at once, so each tool holds this lock while it runs.
    lock = threading.Lock()

    @tool
    def get_history(term: str) -> str:
        """What we already know about a term: when we first saw it, on how many days,
        how many different accounts used it, and any earlier investigation. Free."""
        with lock:
            h = db.term_history(conn, term.lower())
            if h is None:
                return f"No history for '{term}'."
            text = (
                f"first seen {h['first_seen']}, last seen {h['last_seen']}, on {h['days']} days; "
                f"{h['posts']} linked posts from {h['authors']} different accounts."
            )
            if h["last_investigation"]:
                inv = h["last_investigation"]
                text += f" Earlier investigation ({inv['day']}): {inv['meaning']}"
            return text

    @tool
    def search_stored_posts(
        term: str, kind: Literal["usage", "questions"] = "usage", limit: int = 10
    ) -> str:
        """Search posts we already collected (X and Bluesky, all days up to today) that
        contain the term, newest first. kind="usage": posts that use the term (best for
        working out the meaning). kind="questions": posts asking what it means (shows how
        confused people are). Each call returns posts you haven't seen yet. Uses post budget."""
        with lock:
            limit = min(limit, MAX_PER_CALL, evidence.posts_left)
            want_questions = kind == "questions"
            posts = [
                p
                for p in db.search_posts_text(conn, term, day, SCAN_LIMIT)
                if is_question(p["text"]) == want_questions and _key(p) not in evidence.seen
            ]
            return report_posts(evidence, posts[:limit])

    @tool
    def search_bluesky(term: str, questions: bool = False) -> str:
        """Search today's Bluesky posts containing the term. With questions=true, find
        posts where people ask what the term means. Uses post budget."""
        with lock:
            limit = min(MAX_PER_CALL, evidence.posts_left)
            posts = bluesky.search_term(term, limit, day, COMMUNITY, questions=questions)
            db.save_posts(conn, posts, day, COMMUNITY, f"term:{term}")
            return report_posts(evidence, [post_dict(p, day) for p in posts])

    @tool
    def get_replies(post_id: str) -> str:
        """Replies to one post, using an id like 'bluesky:abc123' from earlier results.
        Replies often explain a term. Only Bluesky posts for now. Uses post budget."""
        with lock:
            post = evidence.seen.get(post_id)
            if post is None:
                return f"Unknown post id '{post_id}'. Use an id from earlier results."
            if post["platform"] != "bluesky":
                return "Replies to X posts are not available yet (no X budget)."
            limit = min(MAX_PER_CALL, evidence.posts_left)
            replies = bluesky.replies(post["id"], post["text"], limit, day, COMMUNITY)
            db.save_posts(conn, replies, day, COMMUNITY, f"replies:{post['id']}")
            return report_posts(evidence, [post_dict(p, day) for p in replies])

    return [get_history, search_stored_posts, search_bluesky, get_replies]


def report_posts(evidence: Evidence, posts: list[dict]) -> str:
    """Format tool results for the LLM: compact lines plus the remaining budget."""
    new, repeats = evidence.add(posts)
    lines = [f"{len(new)} new posts" + (f" ({repeats} already seen)" if repeats else "") + ":"]
    lines += [f"[{_key(p)}] @{p['author_handle']} ({p['collected_on']}): {p['text']}" for p in new]
    lines.append(f"budget left: {evidence.posts_left} posts")
    return "\n".join(lines)


def _key(post: dict) -> str:
    return f"{post['platform']}:{post['id']}"


def post_dict(p: Post, day: date) -> dict:
    return {
        "platform": p.platform,
        "id": p.id,
        "author_handle": p.author_handle,
        "text": p.text,
        "collected_on": day.isoformat(),
    }
