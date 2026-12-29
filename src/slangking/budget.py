"""The only way the pipeline reads posts: a wrapper that caps and logs every call.

Every call to a source goes through BudgetGuard. It
1. checks how many posts were already read today on this platform and shrinks or skips
   the call so the hard daily cap is never exceeded, and
2. logs the call (posts returned, estimated cost) to the api_usage table.
"""

import sqlite3
from datetime import UTC, date, datetime, timedelta

from slangking import db
from slangking.sources.base import Account, Post, Source


class BudgetGuard:
    def __init__(
        self, source: Source, conn: sqlite3.Connection, daily_cap: int, cost_per_post: float
    ):
        self.source = source
        self.platform = source.platform
        self.conn = conn
        self.daily_cap = daily_cap
        self.cost_per_post = cost_per_post

    def remaining_today(self, day: date) -> int:
        return max(0, self.daily_cap - db.posts_read(self.conn, day, platform=self.platform))

    def search(self, query: str, limit: int, day: date, community: str) -> list[Post]:
        def fetch(n: int) -> list[Post]:
            return self.source.search(query, n, day)

        return self._fetch("search", query, limit, day, community, fetch)

    def user_posts(self, handle: str, limit: int, day: date, community: str) -> list[Post]:
        def fetch(n: int) -> list[Post]:
            return self.source.user_posts(handle, n, day)

        return self._fetch("user_posts", handle, limit, day, community, fetch)

    def search_term(
        self, term: str, limit: int, day: date, community: str, questions: bool = False
    ) -> list[Post]:
        def fetch(n: int) -> list[Post]:
            return self.source.search_term(term, n, day, questions)

        endpoint = "search_questions" if questions else "search_term"
        return self._fetch(endpoint, term, limit, day, community, fetch)

    def count_term(
        self, term: str, since: date, until: date, day: date, community: str, questions=False
    ) -> dict:
        """Posts per day containing `term` (numbers only, no posts read, so no post budget).
        Logged as one call; on real X the counts endpoint is billed per request."""
        counts = self.source.count_term(term, since, until, questions)
        endpoint = "count_questions" if questions else "count_term"
        self._log(day, community, endpoint, f"{term} {since}..{until}", 0)
        return counts

    def term_scan(
        self, term: str, since: date, until: date, day: date, community: str
    ) -> dict[str, list[Post]]:
        """Bluesky only: the day scans behind its counts, {"YYYY-MM-DD": posts with `term`}.
        Treated like counts: free, capped by the source itself (count_cap per day), so it
        doesn't use the daily post cap. Logged as one call; the query notes how many posts."""
        scans = {}
        d = since
        while d <= until:
            scans[d.isoformat()] = self.source.term_day_posts(term, d)
            d += timedelta(days=1)
        scanned = sum(len(p) for p in scans.values())
        self._log(day, community, "term_scan", f"{term} {since}..{until} ({scanned} scanned)", 0)
        return scans

    def recent_posts(self, handle: str, limit: int, day: date, community: str) -> list[Post]:
        """Bluesky only: an account's latest posts, any day. Counts against the daily cap."""

        def fetch(n: int) -> list[Post]:
            return self.source.recent_posts(handle, n)

        return self._fetch("recent_posts", handle, limit, day, community, fetch)

    def user_profile(self, handle: str, day: date, community: str) -> Account:
        """One author's profile (bio, followers, account age). Logged; reads no posts."""
        account = self.source.user_profile(handle)
        self._log(day, community, "user_profile", handle, 0)
        return account

    def replies(
        self, post_id: str, post_text: str, limit: int, day: date, community: str
    ) -> list[Post]:
        def fetch(n: int) -> list[Post]:
            return self.source.replies(post_id, post_text, n, day)

        return self._fetch("replies", post_id, limit, day, community, fetch)

    def _fetch(self, endpoint, query, limit, day, community, fetch) -> list[Post]:
        """The one path every call takes: shrink to what's left today, call, log.

        `fetch(n)` does the actual source call for n posts.
        """
        allowed = min(limit, self.remaining_today(day))
        if allowed <= 0:
            return []
        posts = fetch(allowed)
        self._log(day, community, endpoint, query, len(posts))
        return posts

    def _log(self, day: date, community: str, endpoint: str, query: str, n: int) -> None:
        db.log_api_call(
            self.conn,
            day=day,
            platform=self.platform,
            community=community,
            endpoint=endpoint,
            query=query,
            posts_returned=n,
            est_cost_usd=n * self.cost_per_post,
            created_at=datetime.now(UTC).isoformat(),
        )
