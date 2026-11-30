"""The only way the pipeline reads posts: a wrapper that caps and logs every call.

Every call to a source goes through BudgetGuard. It
1. checks how many posts were already read today on this platform and shrinks or skips
   the call so the hard daily cap is never exceeded, and
2. logs the call (posts returned, estimated cost) to the api_usage table.
"""

import sqlite3
from datetime import UTC, date, datetime

from slangking import db
from slangking.sources.base import Post, Source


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
        allowed = min(limit, self.remaining_today(day))
        if allowed <= 0:
            return []
        posts = self.source.search(query, allowed, day)
        self._log(day, community, "search", query, len(posts))
        return posts

    def user_posts(self, handle: str, limit: int, day: date, community: str) -> list[Post]:
        allowed = min(limit, self.remaining_today(day))
        if allowed <= 0:
            return []
        posts = self.source.user_posts(handle, allowed, day)
        self._log(day, community, "user_posts", handle, len(posts))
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
