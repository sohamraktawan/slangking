"""Real Bluesky client: plain HTTP calls to the public AT Protocol API (free).

No login by default. If the server refuses a call (403), set BLUESKY_HANDLE and
BLUESKY_APP_PASSWORD: the client then logs in once and sends calls through bsky.social.

Bluesky has no counts endpoint, so count_term reads up to `count_pages_per_day` pages of
search results per day and counts them. Days that fill every page are capped: the count is
"at least this many" (`count_cap` tells the agent tools where the cap is).
"""

import logging
import time
from datetime import UTC, date, datetime, timedelta

import httpx

from slangking.sources.base import Account, Post, SearchRefused, is_question

log = logging.getLogger(__name__)

PUBLIC_URL = "https://public.api.bsky.app/xrpc"
LOGIN_URL = "https://bsky.social/xrpc"
PAGE = 100  # Bluesky's max results per page

# Content labels (from Bluesky's moderation or the author) that keep a post out entirely:
# it never reaches the database, an LLM or the website. "!hide" / "!warn" are moderation
# labels on posts or accounts.
BLOCKED_LABELS = {
    "porn", "sexual", "sexual-figurative", "nudity", "graphic-media", "gore", "nsfl",
    "!hide", "!warn",
}  # fmt: skip


class BlueskySource:
    platform = "bluesky"

    def __init__(
        self,
        handle: str | None = None,
        app_password: str | None = None,
        count_pages_per_day: int = 1,
        client: httpx.Client | None = None,
    ):
        self.http = client or httpx.Client(timeout=20)
        self.handle = handle.lstrip("@") if handle else None  # "@me.bsky.social" works too
        self.app_password = app_password
        self.count_pages_per_day = count_pages_per_day
        self.count_cap = count_pages_per_day * PAGE
        self._token: str | None = None
        self._day_cache: dict[tuple[str, date], list[Post]] = {}  # term search per day

    # --- Source protocol ---

    def search(self, query: str, limit: int, day: date) -> list[Post]:
        return self._search(query, day, limit)

    def search_term(self, term: str, limit: int, day: date, questions: bool = False) -> list[Post]:
        if not questions:
            return self._search(f'"{term}"', day, limit)
        # Bluesky search has no reliable OR, so question posts are filtered here, in code.
        asking = [p for p in self.term_day_posts(term, day) if is_question(p.text)]
        return asking[:limit]

    def count_term(self, term: str, since: date, until: date, questions: bool = False) -> dict:
        counts = {}
        d = since
        while d <= until:
            posts = self.term_day_posts(term, d)
            counts[d.isoformat()] = (
                sum(is_question(p.text) for p in posts) if questions else len(posts)
            )
            d += timedelta(days=1)
        return counts

    def user_posts(self, handle: str, limit: int, day: date) -> list[Post]:
        """The account's own posts from `day` (no reposts). The feed is newest first."""
        start, end = _day_bounds(day)
        out: list[Post] = []
        cursor = None
        while len(out) < limit:
            params = {"actor": handle, "limit": PAGE, "filter": "posts_no_replies"}
            data = self._get("app.bsky.feed.getAuthorFeed", params | _cursor(cursor))
            items = data.get("feed", [])
            own = [i["post"] for i in items if not i.get("reason")]  # skip reposts
            out += [p for p in self._to_posts(own) if start <= p.created_at < end]
            cursor = data.get("cursor")
            oldest = _parse_time(items[-1]["post"]["record"]["createdAt"]) if items else None
            if not cursor or oldest is None or oldest < start:
                break
        return out[:limit]

    def recent_posts(self, handle: str, limit: int) -> list[Post]:
        """The account's latest own posts, any day (who they are and what they talk about)."""
        params = {"actor": handle, "limit": min(PAGE, limit * 2), "filter": "posts_no_replies"}
        data = self._get("app.bsky.feed.getAuthorFeed", params)
        own = self._to_posts([i["post"] for i in data.get("feed", []) if not i.get("reason")])
        return own[:limit]

    def replies(self, post_id: str, post_text: str, limit: int, day: date) -> list[Post]:
        """Direct replies to one post. `post_id` is the post's at:// URI."""
        data = self._get("app.bsky.feed.getPostThread", {"uri": post_id, "depth": 1})
        replies = data.get("thread", {}).get("replies", [])
        posts = self._to_posts([r["post"] for r in replies if "post" in r])  # not deleted
        return posts[:limit]

    def user_profile(self, handle: str) -> Account:
        p = self._profile(handle)
        return Account(
            platform="bluesky",
            handle=p["handle"],
            bio=p.get("description", ""),
            followers=p.get("followersCount", 0),
            created_at=_parse_time(p.get("createdAt") or p["indexedAt"]),
        )

    # --- helpers ---

    def _search(self, q: str, day: date, limit: int) -> list[Post]:
        """Posts matching `q` on `day` (UTC), newest first, following pages up to `limit`."""
        start, end = _day_bounds(day)
        out: list[Post] = []
        cursor = None
        while len(out) < limit:
            params = {
                "q": q, "sort": "latest", "lang": "en", "limit": min(PAGE, limit - len(out)),
                "since": _iso(start), "until": _iso(end),
            }  # fmt: skip
            data = self._get("app.bsky.feed.searchPosts", params | _cursor(cursor))
            out += self._to_posts(data.get("posts", []))
            cursor = data.get("cursor")
            if not cursor or not data.get("posts"):
                break
        return out[:limit]

    def term_day_posts(self, term: str, day: date) -> list[Post]:
        """The day scan: up to count_cap posts containing `term` on `day` (exact phrase).
        Cached, so counts, questions and account stats for one term and day share one search."""
        key = (term.lower(), day)
        if key not in self._day_cache:
            self._day_cache[key] = self._search(f'"{term}"', day, self.count_cap)
        return self._day_cache[key]

    def _to_posts(self, raw: list[dict]) -> list[Post]:
        """API posts -> Posts. Leaves out labeled posts (BLOCKED_LABELS) and posts whose
        author's account age can't be found (e.g. a deactivated account): one odd post must
        not break a whole search."""
        posts = []
        for p in raw:
            if _labeled(p):
                continue
            post = self._to_post(p)
            if post is None:
                log.warning("skipped %s: author account age unknown", p.get("uri"))
                continue
            posts.append(post)
        return posts

    def _to_post(self, p: dict) -> Post | None:
        author = p["author"]
        created = author.get("createdAt")
        if not created:  # rare: ask the profile instead of guessing
            profile = self._profile(author["did"])
            created = profile.get("createdAt") or profile.get("indexedAt")
        if not created:
            return None  # never made up
        return Post(
            platform="bluesky",
            id=p["uri"],
            author_id=author["did"],
            author_handle=author["handle"],
            author_created_at=_parse_time(created),
            text=p["record"].get("text", ""),
            created_at=_parse_time(p["record"]["createdAt"]),
        )

    def _profile(self, actor: str) -> dict:
        return self._get("app.bsky.actor.getProfile", {"actor": actor})

    def _get(self, method: str, params: dict) -> dict:
        """One GET, retried once on 429 / 5xx. A 403 means this call needs a login."""
        base, headers = self._base_and_headers()
        for attempt in range(2):
            r = self.http.get(f"{base}/{method}", params=params, headers=headers)
            if r.status_code == 429 or r.status_code >= 500:
                if attempt == 0:
                    time.sleep(_retry_after(r))
                    continue
            if r.status_code == 403 and not self._token:
                raise SearchRefused(
                    f"Bluesky refused {method} without a login. "
                    "Set BLUESKY_HANDLE and BLUESKY_APP_PASSWORD in .env."
                )
            r.raise_for_status()
            return r.json()
        raise AssertionError("unreachable")

    def _base_and_headers(self) -> tuple[str, dict]:
        if not (self.handle and self.app_password):
            return PUBLIC_URL, {}
        if self._token is None:
            r = self.http.post(
                f"{LOGIN_URL}/com.atproto.server.createSession",
                json={"identifier": self.handle, "password": self.app_password},
            )
            r.raise_for_status()
            self._token = r.json()["accessJwt"]
        return LOGIN_URL, {"Authorization": f"Bearer {self._token}"}


def _labeled(p: dict) -> bool:
    """True if the post or its author carries a blocked label: labels from moderation
    services (post and author) or self-labels the author put on the post."""
    labels = [label["val"] for label in p.get("labels", [])]
    labels += [label["val"] for label in p.get("author", {}).get("labels", [])]
    labels += [v["val"] for v in p.get("record", {}).get("labels", {}).get("values", [])]
    return any(label in BLOCKED_LABELS for label in labels)


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime(day.year, day.month, day.day, tzinfo=UTC)
    return start, start + timedelta(days=1)


def _iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_time(s: str) -> datetime:
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def _cursor(cursor: str | None) -> dict:
    return {"cursor": cursor} if cursor else {}


def _retry_after(r: httpx.Response) -> float:
    try:
        return min(30.0, float(r.headers.get("retry-after", 2)))
    except ValueError:
        return 2.0
