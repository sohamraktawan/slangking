"""X API v2 client, the LangChain search tool the agent calls, and the volume counter."""

import json
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta

import httpx
from langchain_core.tools import BaseTool, tool

from slangking.config import Settings, get_settings
from slangking.schemas import Post
from slangking.tools.mock import MOCK_POSTS, mock_daily_counts

SEARCH_TOOL_NAME = "search_x_posts"

# (term, as_of) -> [(day, count)] for complete days before as_of
VolumeCounter = Callable[[str, date], list[tuple[date, int]]]

# The counts endpoint only reaches back ~7 days from *now*, so ask for 6 complete days.
COUNT_WINDOW_DAYS = 6


class XRateLimitError(RuntimeError):
    pass


class XClient:
    """Minimal client for X API v2 recent search + recent counts (last 7 days)."""

    def __init__(self, bearer_token: str, base_url: str = "https://api.x.com/2", timeout=15.0):
        self._http = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {bearer_token}"},
            timeout=timeout,
        )

    def _get(self, path: str, params: dict) -> dict:
        resp = self._http.get(path, params=params)
        if resp.status_code == 429:
            reset = resp.headers.get("x-rate-limit-reset", "unknown")
            raise XRateLimitError(f"X API rate limit hit; resets at epoch {reset}.")
        resp.raise_for_status()
        return resp.json()

    def search_recent(self, query: str, max_results: int = 25) -> list[Post]:
        body = self._get(
            "/tweets/search/recent",
            {
                "query": query,
                "max_results": max(10, min(max_results, 100)),
                "tweet.fields": "created_at,lang,public_metrics,author_id",
            },
        )
        posts = []
        for item in body.get("data", []):
            m = item.get("public_metrics", {})
            posts.append(
                Post(
                    id=item["id"],
                    text=item["text"],
                    author_id=item.get("author_id"),
                    created_at=item.get("created_at"),
                    lang=item.get("lang"),
                    likes=m.get("like_count", 0),
                    reposts=m.get("retweet_count", 0),
                    replies=m.get("reply_count", 0),
                    quotes=m.get("quote_count", 0),
                )
            )
        return posts

    def count_daily(self, query: str, start: datetime, end: datetime) -> list[tuple[date, int]]:
        body = self._get(
            "/tweets/counts/recent",
            {
                "query": query,
                "granularity": "day",
                "start_time": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "end_time": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )
        return [
            (date.fromisoformat(b["start"][:10]), int(b["tweet_count"]))
            for b in body.get("data", [])
        ]


def term_query(term: str, lang: str | None) -> str:
    q = f'"{term.replace(chr(34), "")}" -is:retweet'
    return f"{q} lang:{lang}" if lang else q


def _client(s: Settings) -> XClient:
    if s.x_bearer_token is None:
        raise RuntimeError("X_BEARER_TOKEN is not set (or set X_USE_MOCK=true).")
    return XClient(s.x_bearer_token.get_secret_value(), s.x_api_base_url)


def make_x_search_tool(settings: Settings | None = None) -> BaseTool:
    """The LangChain tool the discovery agent uses to read X."""
    s = settings or get_settings()
    client = None if s.x_use_mock else _client(s)

    @tool(SEARCH_TOOL_NAME)
    def search_x_posts(query: str) -> str:
        """Search recent public posts on X (last 7 days) and return them as JSON.

        Supports X search operators, e.g. `"no cap" lang:en -is:retweet -is:reply`.
        Prefer queries that surface casual, informal language.
        """
        if client is None:
            posts = MOCK_POSTS
        else:
            try:
                posts = client.search_recent(query, s.x_max_results)
            except (XRateLimitError, httpx.HTTPError) as e:
                return json.dumps({"error": str(e)})
        return json.dumps([p.model_dump() for p in posts])

    return search_x_posts


def make_volume_counter(settings: Settings | None = None) -> VolumeCounter:
    """Daily post volume for a term over the COUNT_WINDOW_DAYS complete days before as_of."""
    s = settings or get_settings()
    if s.x_use_mock:
        return lambda term, as_of: mock_daily_counts(term, as_of, COUNT_WINDOW_DAYS)

    client = _client(s)

    def count(term: str, as_of: date) -> list[tuple[date, int]]:
        end = datetime.combine(as_of, time.min, tzinfo=UTC)
        start = end - timedelta(days=COUNT_WINDOW_DAYS)
        return client.count_daily(term_query(term, s.x_lang), start, end)

    return count
