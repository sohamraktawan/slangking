import sqlite3
from datetime import date
from pathlib import Path

import pytest
from fakes import seed_decoded
from fastapi.testclient import TestClient

from slangking import db
from slangking.api import create_app, open_readonly
from slangking.publish import publish_term
from slangking.safety import load_blocklist

DAY = date(2026, 11, 10)


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    path = tmp_path / "test.db"
    conn = db.connect(path)
    words = tmp_path / "words.txt"
    words.write_text("badword\n")
    seed_decoded(conn, "context goblin", DAY, handle="ann_secret_handle")
    publish_term(conn, "context goblin", DAY, load_blocklist(words))
    seed_decoded(conn, "evalbaiting", DAY, handle="bob_secret_handle", verdict="rising")
    # not published (decoded, but publish not run): must not show
    db.save_candidate(conn, "lgtm", "seen", DAY, [])
    db.save_investigation(conn, term="lgtm", day=DAY, verdict="not_rising",
                          kind="established_word", reason="old acronym", confidence=0.9,
                          recheck_on=None, signals={}, tool_rounds=1, model="f",
                          created_at="t")  # fmt: skip
    db.set_status(conn, "lgtm", "not_rising", "old acronym", DAY)
    conn.close()
    return TestClient(create_app(path, mock=True))


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"ok": True, "published": 1, "mock": True}


def test_only_published_terms_are_listed(client: TestClient) -> None:
    [t] = client.get("/api/terms").json()
    assert t["term"] == "context goblin" and t["published_on"] == "2026-11-10"
    assert t["example"] == "i'm a context goblin"


def test_term_detail_has_the_context(client: TestClient) -> None:
    d = client.get("/api/terms/Context%20Goblin").json()
    assert d["meaning"] == "too much context" and d["who_uses_it"] == "ML engineers"
    assert d["investigation"]["verdict"] == "rising"
    assert d["signals"]["posts_per_day"] == [{"day": "2026-11-10", "x": 5, "bluesky": 1}]
    assert client.get("/api/terms/evalbaiting").status_code == 404  # not published


def test_judged_terms_behind_the_toggle(client: TestClient) -> None:
    [j] = client.get("/api/judged").json()
    assert j["term"] == "lgtm" and j["status"] == "not_rising" and j["reason"] == "old acronym"


def test_no_author_handles_anywhere(client: TestClient) -> None:
    responses = [client.get(u).text for u in
                 ("/api/terms", "/api/terms/context%20goblin", "/api/judged")]  # fmt: skip
    assert not any("secret_handle" in r for r in responses)


def test_page_is_served(client: TestClient) -> None:
    assert "textContent" in client.get("/").text


def test_readonly_connection(tmp_path: Path) -> None:
    path = tmp_path / "x.db"
    db.connect(path).close()
    conn = open_readonly(path)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("INSERT INTO terms VALUES ('t', 'candidate', 'd', 'd', 'r', '', NULL, NULL)")
