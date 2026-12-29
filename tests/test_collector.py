from datetime import date

from slangking import db
from slangking.budget import BudgetGuard
from slangking.collector import collect
from slangking.communities import Community
from slangking.sources.mock import MockSource

DAY = date(2026, 11, 15)
AI = Community(
    name="ai",
    x_accounts=["mock_ai_founder"],
    x_queries=["LLM"],
    bluesky_accounts=["mock_bsky_user"],
    daily_post_budget=90,
)
CONFUSION = Community(name="confusion", x_queries=['"what does" "mean"'], daily_post_budget=50)


def _setup(x_cap: int = 1000):
    conn = db.connect(":memory:")
    x = BudgetGuard(MockSource("x"), conn, x_cap, 0.0)
    bluesky = BudgetGuard(MockSource("bluesky"), conn, 1000, 0.0)
    return conn, x, bluesky


def test_each_community_stays_within_its_budget() -> None:
    conn, x, bluesky = _setup()
    results = collect(conn, DAY, [AI, CONFUSION], x, bluesky)
    assert [(r.community, r.posts_read) for r in results] == [("ai", 90), ("confusion", 50)]
    assert conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0] == 140


def test_running_twice_on_one_day_spends_nothing_more() -> None:
    conn, x, bluesky = _setup()
    collect(conn, DAY, [AI, CONFUSION], x, bluesky)
    again = collect(conn, DAY, [AI, CONFUSION], x, bluesky)
    assert sum(r.posts_read for r in again) == 0
    assert db.posts_read(conn, DAY) == 140


def test_global_x_cap_beats_community_budgets() -> None:
    conn, x, bluesky = _setup(x_cap=40)
    collect(conn, DAY, [AI, CONFUSION], x, bluesky)
    assert db.posts_read(conn, DAY, platform="x") == 40


def test_duplicate_posts_are_stored_once() -> None:
    conn, x, bluesky = _setup()
    posts = MockSource("x").search("LLM", 10, DAY)
    assert db.save_posts(conn, posts, DAY, "ai", "LLM") == 10
    assert db.save_posts(conn, posts, DAY, "ai", "LLM") == 0


def test_curated_timelines_are_labelled() -> None:
    conn, x, bluesky = _setup()
    collect(conn, DAY, [AI], x, bluesky)
    queries = {r[0] for r in conn.execute("SELECT DISTINCT query FROM posts")}
    assert "@mock_ai_founder" in queries and "LLM" in queries
