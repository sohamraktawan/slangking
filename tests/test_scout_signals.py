"""The Scout's signals: phrases and their counts, computed in code before the Scout runs."""

from datetime import date, timedelta

from slangking import db
from slangking.scout_signals import PhraseStats, phrases

DAY = date(2026, 11, 20)


def _add(conn, day: date, texts: list[str], community: str = "c") -> None:
    for i, text in enumerate(texts):
        conn.execute(
            "INSERT INTO posts VALUES ('x', ?, 'id', ?, '2020-01-01', ?, 't', ?, ?, 'q')",
            (f"{day}-{community}-{i}", f"acct{i % 3}", text, day.isoformat(), community),
        )


def test_phrases_skip_junk_and_stopword_edges() -> None:
    p = phrases("Total context goblin at https://x.co/a with @someone #ai 2026 $GPTCOIN")
    assert {"context goblin", "total context goblin", "goblin", "gptcoin"} <= p
    assert not any("http" in x or "someone" in x or x == "ai" or "2026" in x for x in p)
    assert "goblin at" not in p and "the" not in phrases("the end")  # stopword edges


def test_novelty_compares_this_week_with_the_weeks_before() -> None:
    conn = db.connect(":memory:")
    for d in range(7, 35):  # the 4 weeks before: "rizz" in every post, no goblins
        _add(conn, DAY - timedelta(days=d), ["rizz again", "evals matter"])
    _add(conn, DAY, ["context goblin energy", "rizz again", "context goblin moment"])
    _add(conn, DAY, ["context goblin from an agent"], community="investigator")  # not ours
    today = db.posts_on(conn, DAY)
    stats = PhraseStats(conn, DAY, today)
    goblin, rizz = stats.get("context goblin"), stats.get("rizz")
    assert goblin.post_count == 2 and goblin.distinct_accounts == 2
    assert goblin.novelty_ratio > 10 > rizz.novelty_ratio  # new vs flat
    top = stats.table([p["text"] for p in today], size=3)
    assert {r.phrase for r in top} == {"context goblin", "context", "goblin"}  # most novel


def test_no_older_posts_means_no_novelty() -> None:
    conn = db.connect(":memory:")
    _add(conn, DAY, ["context goblin"])
    stats = PhraseStats(conn, DAY, db.posts_on(conn, DAY))
    assert stats.get("context goblin").novelty_ratio is None
    assert "no history" in stats.get("context goblin").line()
