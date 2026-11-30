from slangking import db


def test_connect_creates_tables_and_logs_a_call() -> None:
    conn = db.connect(":memory:")
    db.log_llm_call(conn, "anthropic", "claude-haiku-5-5", "ping", 420, "2026-11-30T00:00:00")
    row = conn.execute("SELECT * FROM llm_calls").fetchone()
    assert row["model"] == "claude-haiku-5-5"
    assert row["latency_ms"] == 420


def test_init_db_is_safe_to_run_twice() -> None:
    conn = db.connect(":memory:")
    db.init_db(conn)  # second time: must not fail or drop data


def test_connect_creates_missing_folder(tmp_path) -> None:
    path = tmp_path / "nested" / "slangking.db"
    db.connect(path).close()
    assert path.exists()
