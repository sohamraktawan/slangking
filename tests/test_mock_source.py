from datetime import date, timedelta

from slangking.sources.mock import CATCHPHRASE_AUTHOR, PLANTED_TERMS, MockSource

AI_QUERY = "LLM lang:en"
DAY = date(2026, 11, 15)


def _posts_with(term: str, day: date) -> list:
    src = MockSource("x")
    posts = src.search(AI_QUERY, 300, day) + src.search('"what does" "mean"', 300, day)
    return [p for p in posts if term in p.text]


def test_same_day_and_query_give_same_posts() -> None:
    a = MockSource("x").search(AI_QUERY, 50, DAY)
    b = MockSource("x").search(AI_QUERY, 50, DAY)
    assert a == b


def test_smaller_limit_returns_a_prefix() -> None:
    # Re-runs with less budget must return posts we already have, so dedup works.
    full = MockSource("x").search(AI_QUERY, 50, DAY)
    assert MockSource("x").search(AI_QUERY, 10, DAY) == full[:10]


def test_planted_term_grows_in_posts_and_authors() -> None:
    term = PLANTED_TERMS[1]  # evalbaiting
    early = _posts_with(term.term, term.start)
    later = _posts_with(term.term, term.start + timedelta(days=7))
    assert len(later) > 2 * len(early)
    assert len({p.author_handle for p in later}) > len({p.author_handle for p in early})


def test_nothing_before_a_term_starts() -> None:
    term = PLANTED_TERMS[3]  # vibe fork
    assert _posts_with(term.term, term.start - timedelta(days=1)) == []


def test_catchphrase_has_one_author() -> None:
    posts = [p for d in range(10) for p in _posts_with("tensored", DAY + timedelta(days=d))]
    assert posts
    assert {p.author_handle for p in posts} == {CATCHPHRASE_AUTHOR}


def test_bot_accounts_are_brand_new() -> None:
    posts = [p for p in MockSource("x").search(AI_QUERY, 500, DAY) if "GPTCOIN" in p.text]
    assert posts
    assert all((p.created_at - p.author_created_at).days <= 4 for p in posts)


def test_bluesky_handles() -> None:
    posts = MockSource("bluesky").search("LLM", 20, DAY)
    assert all(p.platform == "bluesky" and p.author_handle.endswith(".bsky.social") for p in posts)
