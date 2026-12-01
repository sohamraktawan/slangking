from datetime import date

from slangking import db
from slangking.skeptic_tools import author_stats, usage_by_day

DAY = date(2026, 11, 15)


def _post(handle, text, created="2026-11-15T10:00:00+00:00", account="2020-01-01T00:00:00+00:00"):
    return {
        "author_handle": handle,
        "text": text,
        "created_at": created,
        "author_created_at": account,
        "collected_on": "2026-11-15",
    }


def test_one_person_shows_up_in_author_stats() -> None:
    posts = [_post("tess", "absolutely tensored")] * 9 + [_post("bob", "absolutely tensored lol")]
    text = author_stats(posts, "absolutely tensored")
    assert "2 different accounts" in text and "the top account wrote 90% of uses" in text
    assert "tess" not in text and "bob" not in text  # numbers only, never handles


def test_bots_and_copies_show_up_in_author_stats() -> None:
    bot = "2026-11-14T00:00:00+00:00"  # account created a day before posting
    posts = [_post(f"bot{i}", "gptcoin to the moon", account=bot) for i in range(5)]
    text = author_stats(posts, "gptcoin")
    assert "100% of uses are from accounts under 30 days old" in text
    assert "100% of uses are exact copies" in text


def test_question_posts_are_not_counted_as_uses() -> None:
    posts = [_post("a", "what does evalbaiting mean?"), _post("b", "stop evalbaiting")]
    assert author_stats(posts, "evalbaiting").startswith("1 posts use the term (plus 1 asking")


def test_usage_by_day() -> None:
    conn = db.connect(":memory:")
    rows = [("1", "2026-11-14", "evalbaiting again"), ("2", "2026-11-15", "evalbaiting"),
            ("3", "2026-11-15", "evalbaiting x"), ("4", "2026-11-15", "unrelated")]  # fmt: skip
    for post_id, day, text in rows:
        sql = "INSERT INTO posts VALUES ('x', ?, 'a', 'a', '2020', ?, 't', ?, 'c', 'q')"
        conn.execute(sql, (post_id, text, day))
    text = usage_by_day(conn, "evalbaiting", DAY)
    assert "2026-11-14: 1 of 1" in text and "2026-11-15: 2 of 3" in text
