import sqlite3
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from slangking import db
from slangking.api import create_app, open_readonly


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    path = tmp_path / "test.db"
    conn = db.connect(path)
    posts = [
        ("1", "ann_secret_handle", "i'm a context goblin", "2026-11-09"),
        ("2", "bob_secret_handle", "context goblin hours", "2026-11-10"),
        ("3", "cat_secret_handle", "big evalbaiting energy", "2026-11-10"),
    ]
    for post_id, handle, text, day in posts:
        conn.execute(
            "INSERT INTO posts VALUES ('x', ?, ?, ?, '2020-01-01', ?, 't', ?, 'c', 'q')",
            (post_id, handle, handle, text, day),
        )
    two = [{"platform": "x", "id": "1"}, {"platform": "x", "id": "2"}]
    db.save_candidate(conn, "context goblin", "new", date(2026, 11, 9), two)
    db.save_candidate(conn, "context goblin", "new", date(2026, 11, 10), [])
    db.save_candidate(
        conn, "evalbaiting", "new", date(2026, 11, 10), [{"platform": "x", "id": "3"}]
    )
    db.save_investigation(
        conn, "context goblin", date(2026, 11, 10), "stuffs too much context", "noun",
        0.6, "2 posts", ["x:1"], ["x:1", "x:2"], 2, 2, "fake", "2026-11-10T00:00:00",
    )  # fmt: skip
    db.log_safety_check(conn, "blockedterm", True, "slur", "r", "fake", "t")
    db.set_status(conn, "context goblin", "accepted", "all checks fine", date(2026, 11, 10))
    db.save_verification(
        conn, [], term="context goblin", day=date(2026, 11, 10), mode="agent", verdict="accept",
        reason="all checks fine", reinvestigate_request=None, tool_calls=0, api_calls=0,
        input_tokens=0, output_tokens=0, cost_usd=0.0, latency_ms=1, created_at="t",
        checks=[{"name": "account_concentration", "measured": 0.4, "threshold": "> 60% fatal",
                 "evidence": ["2 usage posts from 2 accounts; top 3 wrote 2", "x:1"],
                 "effect": "ok", "note": ""}],
    )  # fmt: skip
    conn.close()
    return TestClient(create_app(path, mock=True))


def test_list_terms(client: TestClient) -> None:
    terms = {t["term"]: t for t in client.get("/api/terms").json()}
    assert set(terms) == {"context goblin", "evalbaiting"}
    goblin = terms["context goblin"]
    assert goblin["meaning"] == "stuffs too much context" and goblin["confidence"] == 0.6
    assert goblin["accounts"] == 2 and goblin["days_seen"] == 2
    assert goblin["example"] == "i'm a context goblin"
    assert terms["evalbaiting"]["confidence"] is None  # not investigated yet
    assert goblin["status"] == "accepted" and terms["evalbaiting"]["status"] == "candidate"
    assert terms["evalbaiting"]["example"] == "big evalbaiting energy"


def test_term_detail(client: TestClient) -> None:
    d = client.get("/api/terms/Context Goblin").json()  # case doesn't matter
    assert d["usage"] == "noun"
    assert d["status_reason"] == "all checks fine" and d["verifier_mode"] == "agent"
    assert d["checks"][0]["name"] == "account_concentration"
    assert d["examples"] == ["i'm a context goblin", "context goblin hours"]
    assert d["posts_per_day"] == [
        {"day": "2026-11-09", "posts": 1},
        {"day": "2026-11-10", "posts": 1},
    ]


def test_unknown_term_is_404(client: TestClient) -> None:
    assert client.get("/api/terms/nope").status_code == 404


def test_nothing_unsafe_or_private_leaks(client: TestClient) -> None:
    everything = (
        client.get("/api/terms").text
        + client.get("/api/terms/context goblin").text
        + client.get("/api/terms/evalbaiting").text
    )
    assert "blockedterm" not in everything  # blocked terms only live in safety_checks
    assert "secret_handle" not in everything  # counts of accounts, never who
    assert client.get("/api/terms/blockedterm").status_code == 404


def test_health_and_page(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"ok": True, "terms": 2, "mock": True}
    page = client.get("/")
    assert page.status_code == 200 and "<title>SlangKing</title>" in page.text


def test_api_connection_is_read_only(tmp_path: Path) -> None:
    path = tmp_path / "ro.db"
    db.connect(path).close()
    ro = open_readonly(path)  # the same function the API uses for every request
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        ro.execute(
            "INSERT INTO terms (term, status, first_seen, last_seen, scout_reason)"
            " VALUES ('x', 'candidate', 'a', 'b', 'c')"
        )
