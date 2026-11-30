from datetime import date

from slangking import db
from slangking.budget import BudgetGuard
from slangking.sources.mock import MockSource

DAY = date(2026, 11, 15)


def test_call_is_trimmed_to_the_daily_cap() -> None:
    conn = db.connect(":memory:")
    guard = BudgetGuard(MockSource("x"), conn, daily_cap=100, cost_per_post=0.01)
    assert len(guard.search("LLM", 80, DAY, "c")) == 80
    assert len(guard.search("evals", 80, DAY, "c")) == 20  # only 20 left
    assert guard.search("agents", 80, DAY, "c") == []  # cap reached
    assert db.posts_read(conn, DAY, platform="x") == 100


def test_cap_resets_the_next_day() -> None:
    conn = db.connect(":memory:")
    guard = BudgetGuard(MockSource("x"), conn, daily_cap=10, cost_per_post=0.0)
    guard.search("LLM", 10, DAY, "c")
    assert len(guard.search("LLM", 10, date(2026, 11, 16), "c")) == 10


def test_every_call_is_logged_with_cost() -> None:
    conn = db.connect(":memory:")
    guard = BudgetGuard(MockSource("x"), conn, daily_cap=1000, cost_per_post=0.005)
    guard.user_posts("mock_ai_founder", 40, DAY, "ai_twitter")
    row = conn.execute("SELECT * FROM api_usage").fetchone()
    assert row["endpoint"] == "user_posts"
    assert row["query"] == "mock_ai_founder"
    assert row["posts_returned"] == 40
    assert row["est_cost_usd"] == 40 * 0.005


def test_term_search_and_replies_go_through_the_guard() -> None:
    conn = db.connect(":memory:")
    guard = BudgetGuard(MockSource("bluesky"), conn, daily_cap=5, cost_per_post=0.0)
    assert len(guard.search_term("context goblin", 50, DAY, "investigator")) <= 5
    guard.replies("p1", "context goblin", 50, DAY, "investigator")
    assert db.posts_read(conn, DAY, platform="bluesky") <= 5
    endpoints = {r[0] for r in conn.execute("SELECT endpoint FROM api_usage")}
    assert endpoints <= {"search_term", "replies"}
