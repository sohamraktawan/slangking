"""BlueskySource against fake HTTP responses (httpx.MockTransport): no network."""

from datetime import date

import httpx
import pytest
from pydantic import ValidationError

from slangking.sources.bluesky import BlueskySource, SearchRefused

DAY = date(2026, 12, 21)


def post_json(i: int, text: str = "hello", created: str = "2026-12-21T10:00:00Z") -> dict:
    return {
        "uri": f"at://did:plc:a{i}/app.bsky.feed.post/{i}",
        "author": {
            "did": f"did:plc:a{i}",
            "handle": f"user{i}.bsky.social",
            "createdAt": "2024-01-01T00:00:00Z",
        },
        "record": {"text": text, "createdAt": created},
    }


def source(handler, **kwargs) -> tuple[BlueskySource, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    client = httpx.Client(transport=httpx.MockTransport(record))
    return BlueskySource(client=client, **kwargs), seen


def test_search_maps_posts_and_sends_day_window():
    src, seen = source(lambda r: httpx.Response(200, json={"posts": [post_json(1, "vibe")]}))
    [p] = src.search("LLM", 10, DAY)
    assert (p.platform, p.id, p.author_id, p.text) == (
        "bluesky", "at://did:plc:a1/app.bsky.feed.post/1", "did:plc:a1", "vibe",
    )  # fmt: skip
    q = seen[0].url.params
    assert seen[0].url.host == "public.api.bsky.app"
    assert (q["since"], q["until"], q["sort"]) == (
        "2026-12-21T00:00:00Z", "2026-12-22T00:00:00Z", "latest",
    )  # fmt: skip
    assert "authorization" not in seen[0].headers  # no login by default


def test_search_follows_cursor_until_limit():
    def handler(r):
        page = int(r.url.params.get("cursor", 0))
        posts = [post_json(page * 100 + i) for i in range(int(r.url.params["limit"]))]
        return httpx.Response(200, json={"posts": posts, "cursor": str(page + 1)})

    src, seen = source(handler)
    assert len(src.search("LLM", 150, DAY)) == 150
    assert [r.url.params["limit"] for r in seen] == ["100", "50"]


def test_count_term_counts_each_day_and_shares_search_with_questions():
    def handler(r):
        posts = [post_json(1, "what does sloptimize mean?"), post_json(2, "sloptimize it")]
        return httpx.Response(200, json={"posts": posts})

    src, seen = source(handler)
    counts = src.count_term("sloptimize", date(2026, 12, 20), DAY)
    questions = src.count_term("sloptimize", date(2026, 12, 20), DAY, questions=True)
    assert counts == {"2026-12-20": 2, "2026-12-21": 2}
    assert questions == {"2026-12-20": 1, "2026-12-21": 1}
    assert len(seen) == 2  # one search per day, reused for the question count
    assert seen[0].url.params["q"] == '"sloptimize"'
    assert src.count_cap == 100


def test_user_posts_keeps_own_posts_from_the_day():
    feed = [
        {"post": post_json(1, created="2026-12-22T01:00:00Z")},  # next day
        {"post": post_json(2, created="2026-12-21T12:00:00Z")},
        {"post": post_json(3, created="2026-12-21T11:00:00Z"), "reason": {"$type": "repost"}},
        {"post": post_json(4, created="2026-12-20T23:00:00Z")},  # older: stop paging
    ]
    src, seen = source(lambda r: httpx.Response(200, json={"feed": feed, "cursor": "next"}))
    assert [p.text for p in src.user_posts("someone.bsky.social", 10, DAY)] == ["hello"]
    assert len(seen) == 1


def test_replies_skip_deleted_posts():
    thread = {"thread": {"post": post_json(1), "replies": [
        {"post": post_json(2, "it means x")}, {"notFound": True, "uri": "at://gone"},
    ]}}  # fmt: skip
    src, _ = source(lambda r: httpx.Response(200, json=thread))
    assert [p.text for p in src.replies("at://x", "", 5, DAY)] == ["it means x"]


def test_profile():
    profile = {
        "handle": "a.bsky.social",
        "description": "ML",
        "followersCount": 7,
        "createdAt": "2023-05-01T00:00:00Z",
        "indexedAt": "2023-05-02T00:00:00Z",
    }
    src, _ = source(lambda r: httpx.Response(200, json=profile))
    a = src.user_profile("a.bsky.social")
    assert (a.bio, a.followers, a.created_at.year) == ("ML", 7, 2023)


def test_retries_once_on_429(monkeypatch):
    monkeypatch.setattr("slangking.sources.bluesky.time.sleep", lambda s: None)
    responses = [httpx.Response(429), httpx.Response(200, json={"posts": []})]
    src, seen = source(lambda r: responses.pop(0))
    assert src.search("LLM", 10, DAY) == []
    assert len(seen) == 2


def test_403_without_login_says_how_to_fix():
    src, _ = source(lambda r: httpx.Response(403, text="Forbidden"))
    with pytest.raises(SearchRefused, match="BLUESKY_APP_PASSWORD"):
        src.search("LLM", 10, DAY)


def test_logs_in_once_when_password_set():
    def handler(r):
        if r.url.path.endswith("createSession"):
            return httpx.Response(200, json={"accessJwt": "tok"})
        return httpx.Response(200, json={"posts": []})

    src, seen = source(handler, handle="me.bsky.social", app_password="app-pw")
    src.search("a", 10, DAY)
    src.search("b", 10, DAY)
    assert [r.url.path.rsplit("/", 1)[-1] for r in seen] == [
        "com.atproto.server.createSession", "app.bsky.feed.searchPosts",
        "app.bsky.feed.searchPosts",
    ]  # fmt: skip
    assert seen[1].url.host == "bsky.social"
    assert seen[1].headers["authorization"] == "Bearer tok"


def test_settings_refuse_mixing_mock_and_real(make_settings):
    with pytest.raises(ValidationError, match="mixes mock and real"):
        make_settings(x_source="mock", bluesky_source="live")
    with pytest.raises(ValidationError, match="LOOKUPS=live"):
        make_settings(x_source="off", bluesky_source="live")  # mock lookups: refused
    with pytest.raises(ValidationError, match="LANGSMITH_TRACING"):
        make_settings(x_source="off", bluesky_source="live", lookups="live", langsmith_tracing=True)
    live = make_settings(x_source="off", bluesky_source="live", lookups="live")
    assert not live.use_mock_sources
    assert live.database.name == "slangking.db"


def test_labeled_posts_are_dropped_everywhere():
    adult = post_json(2, "nsfw")
    adult["labels"] = [{"val": "porn"}]
    self_labeled = post_json(3, "self")
    self_labeled["record"]["labels"] = {"values": [{"val": "nudity"}]}
    hidden_author = post_json(4, "author")
    hidden_author["author"]["labels"] = [{"val": "!hide"}]
    posts = [post_json(1, "clean"), adult, self_labeled, hidden_author]

    def handler(r):
        if r.url.path.endswith("getPostThread"):
            return httpx.Response(200, json={"thread": {"replies": [{"post": p} for p in posts]}})
        return httpx.Response(200, json={"posts": posts, "feed": [{"post": p} for p in posts]})

    src, _ = source(handler)
    assert [p.text for p in src.search("LLM", 10, DAY)] == ["clean"]
    assert [p.text for p in src.user_posts("a", 10, DAY)] == ["clean"]
    assert [p.text for p in src.recent_posts("a", 10)] == ["clean"]
    assert [p.text for p in src.replies("at://x", "", 10, DAY)] == ["clean"]


def test_a_post_without_account_age_is_skipped_not_fatal():
    odd = post_json(2, "odd")
    del odd["author"]["createdAt"]

    def handler(r):
        if r.url.path.endswith("getProfile"):
            return httpx.Response(200, json={"handle": "gone.bsky.social"})  # no dates at all
        return httpx.Response(200, json={"posts": [post_json(1, "fine"), odd]})

    src, _ = source(handler)
    assert [p.text for p in src.search("LLM", 10, DAY)] == ["fine"]
