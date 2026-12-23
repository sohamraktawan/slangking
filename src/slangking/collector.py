"""Collector (plain code, no LLM): once a day, read posts for every community and store them."""

import logging
import sqlite3
from dataclasses import dataclass
from datetime import date

import httpx

from slangking import db
from slangking.budget import BudgetGuard
from slangking.communities import Community
from slangking.sources.base import SearchRefused

log = logging.getLogger(__name__)


@dataclass
class CommunityResult:
    community: str
    posts_read: int = 0
    new_posts: int = 0


def collect(
    conn: sqlite3.Connection,
    day: date,
    communities: list[Community],
    x: BudgetGuard,
    bluesky: BudgetGuard,
) -> list[CommunityResult]:
    return [_collect_one(conn, day, c, x, bluesky) for c in communities]


def _collect_one(
    conn: sqlite3.Connection, day: date, c: Community, x: BudgetGuard, bluesky: BudgetGuard
) -> CommunityResult:
    result = CommunityResult(c.name)

    # What's left of this community's budget today. Re-running on the same day reads 0.
    remaining = c.daily_post_budget - db.posts_read(conn, day, community=c.name)

    # Every (fetch function, account or query) this community reads from.
    calls = (
        [(x.user_posts, handle) for handle in c.x_accounts]
        + [(x.search, query) for query in c.x_queries]
        + [(bluesky.user_posts, handle) for handle in c.bluesky_accounts]
    )
    if not calls:
        return result
    per_call = remaining // len(calls)  # split the budget evenly
    if per_call <= 0:
        return result

    for fetch, arg in calls:
        try:
            posts = fetch(arg, per_call, day, c.name)
        except (httpx.HTTPError, SearchRefused) as e:  # one failed call must not stop the day
            log.warning("skipped %s %r: %s", c.name, arg, e)
            continue
        result.posts_read += len(posts)
        # Timelines of our curated accounts are labelled "@handle": we read ~equal numbers
        # of posts from each, so they are oversampled compared with searched posts.
        label = f"@{arg}" if fetch in (x.user_posts, bluesky.user_posts) else arg
        result.new_posts += db.save_posts(conn, posts, day, c.name, label)
    return result
