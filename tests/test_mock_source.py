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


def test_bot_accounts_are_brand_new() -> None:
    posts = [p for p in MockSource("x").search(AI_QUERY, 500, DAY) if "GPTCOIN" in p.text]
    assert posts
    assert all((p.created_at - p.author_created_at).days <= 4 for p in posts)


def test_bluesky_handles() -> None:
    posts = MockSource("bluesky").search("LLM", 20, DAY)
    assert all(p.platform == "bluesky" and p.author_handle.endswith(".bsky.social") for p in posts)


def test_term_search_only_returns_posts_with_the_term_and_grows() -> None:
    term = PLANTED_TERMS[1]  # evalbaiting
    src = MockSource("x")
    early = src.search_term(term.term, 100, term.start + timedelta(days=1))
    later = src.search_term(term.term, 100, term.start + timedelta(days=8))
    assert later and all(term.term in p.text for p in early + later)
    assert len(later) > len(early)
    asks = src.search_term(term.term, 100, term.start + timedelta(days=8), questions=True)
    assert asks and all("mean" in p.text or "saying" in p.text for p in asks)


def test_term_search_decoys_and_unknown_terms() -> None:
    src = MockSource("x")
    tess = src.search_term("absolutely tensored", 50, DAY)
    assert {p.author_handle for p in tess} == {CATCHPHRASE_AUTHOR}
    assert src.search_term("never heard of it", 50, DAY) == []


def test_replies_sometimes_explain_the_term() -> None:
    term = PLANTED_TERMS[0]
    src = MockSource("bluesky")
    replies = [
        r.text
        for i in range(20)
        for r in src.replies(f"post{i}", f"such a {term.term} today", 10, DAY)
    ]
    assert any(term.meaning in r for r in replies)
    assert src.replies("p1", "t", 10, DAY) == src.replies("p1", "t", 10, DAY)  # deterministic


def test_verifier_test_cases_are_in_the_mock() -> None:
    from slangking.sources.mock import PLANTED_BY_TERM

    viral = PLANTED_BY_TERM["yapflation"]
    assert viral.adopters(viral.start) >= 20  # wide from day 1: low concentration
    assert PLANTED_BY_TERM["orca-9"].decoy and PLANTED_BY_TERM["sparse grafting"].decoy
    ghost = MockSource("x").search_term("ghost prompt", 300, DAY)
    hidden = sum("hid" in p.text for p in ghost)
    never_sent = sum("never" in p.text for p in ghost)
    assert hidden and never_sent  # both meanings are in use


def test_catchphrase_has_a_few_friends_but_one_main_author() -> None:
    posts = [p for d in range(15) for p in _posts_with("tensored", DAY + timedelta(days=d))]
    authors = [p.author_handle for p in posts]
    assert authors.count(CATCHPHRASE_AUTHOR) / len(authors) > 0.6
    assert len(set(authors)) > 1
