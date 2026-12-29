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


def test_old_database_gets_the_examples_column(tmp_path) -> None:
    import sqlite3

    path = tmp_path / "old.db"
    old = sqlite3.connect(path)  # a decodings table from before written examples
    old.execute("CREATE TABLE decodings (id INTEGER PRIMARY KEY, term TEXT, example_posts TEXT)")
    old.execute("INSERT INTO decodings (term, example_posts) VALUES ('t', '[]')")
    old.commit()
    old.close()
    conn = db.connect(path)
    assert conn.execute("SELECT examples FROM decodings").fetchone()[0] == "[]"
