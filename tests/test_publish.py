from datetime import date

from fakes import Env, seed_decoded

from slangking import db
from slangking.publish import publish_term

DAY = date(2026, 11, 10)


def test_publishing_saves_a_public_snapshot() -> None:
    env = Env()
    seed_decoded(env.conn, "context goblin", DAY, handle="ann_secret_handle")
    assert publish_term(env.conn, "context goblin", DAY, env.blocklist) == "published"
    [snap] = db.published_on(env.conn, DAY)
    assert snap["meaning"] == "too much context"
    assert snap["examples"] == ["i'm a context goblin"]
    assert snap["investigation"]["verdict"] == "rising"
    assert snap["signals"]["posts_per_day"][0]["x"] == 5
    pages = [p["url"] for p in snap["signals"]["web_pages"]]
    assert pages == ["https://ok.example"]  # the page matching the word list is left out
    assert "ann_secret_handle" not in str(snap)
    assert db.term_row(env.conn, "context goblin")["status"] == "published"


def test_a_word_list_hit_in_the_meaning_removes_the_term() -> None:
    env = Env()
    seed_decoded(env.conn, "context goblin", DAY, meaning="a badword thing")
    assert publish_term(env.conn, "context goblin", DAY, env.blocklist) == "removed"
    assert db.term_row(env.conn, "context goblin") is None
    assert db.published(env.conn) == []
    assert "context goblin" in db.blocked_terms(env.conn)  # never proposed again


def test_dirty_examples_are_left_out() -> None:
    env = Env()
    seed_decoded(env.conn, "context goblin", DAY, example="what a badword goblin")
    publish_term(env.conn, "context goblin", DAY, env.blocklist)
    assert db.published(env.conn)[0]["examples"] == []


def test_not_decoded_is_not_published() -> None:
    env = Env()
    db.save_candidate(env.conn, "vibe fork", "seen", DAY, [])
    assert publish_term(env.conn, "vibe fork", DAY, env.blocklist) == "not decoded"


def test_no_real_post_is_published() -> None:
    env = Env()
    post = "@bob.example.com and ann both say context goblin"
    seed_decoded(env.conn, "context goblin", DAY, example="i'm such a context goblin",
                 post_text=post)  # fmt: skip
    publish_term(env.conn, "context goblin", DAY, env.blocklist)
    [snap] = db.published_on(env.conn, DAY)
    assert snap["examples"] == ["i'm such a context goblin"]  # the written sentence only
    assert "bob" not in str(snap)
