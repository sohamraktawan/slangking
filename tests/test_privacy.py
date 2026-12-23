"""purge_raw deletes raw personal data and keeps the scrubbed, public results."""

from datetime import date

from fakes import Env, seed_decoded

from slangking import db
from slangking.privacy import purge_raw, raw_data_counts
from slangking.publish import publish_term

DAY = date(2026, 11, 10)


def test_purge_deletes_posts_and_handles_but_keeps_results() -> None:
    env = Env()
    seed_decoded(env.conn, "context goblin", DAY, handle="ann_h")
    publish_term(env.conn, "context goblin", DAY, env.blocklist)
    env.conn.execute("UPDATE terms SET scout_reason = 'first used by ann_h and @bob'")
    db.log_api_call(env.conn, day=DAY, platform="bluesky", community="ai", endpoint="user_posts",
                    query="@ann_h", posts_returned=3, est_cost_usd=0.0, created_at="t")  # fmt: skip

    removed = purge_raw(env.conn)

    assert removed["posts"] == 1
    assert all(n == 0 for n in raw_data_counts(env.conn).values())  # nothing raw left
    assert db.term_row(env.conn, "context goblin")["scout_reason"] == (
        "first used by someone and someone"
    )
    usage = env.conn.execute("SELECT query, posts_returned FROM api_usage").fetchone()
    assert tuple(usage) == ("", 3)  # the count stays, the handle goes
    assert db.published_on(env.conn, DAY)[0]["meaning"] == "too much context"  # results stay
