import json
import re
from datetime import date
from pathlib import Path

import pytest
from fakes import FakeLLM, ScriptedAgentLLM, tool_call

from slangking import db
from slangking.budget import BudgetGuard
from slangking.investigator import Models, investigate
from slangking.schemas import Investigation
from slangking.sources.mock import MockSource

DAY = date(2026, 11, 15)
TERM = "evalbaiting"


@pytest.fixture
def conn():
    conn = db.connect(":memory:")
    # Two stored posts using the term, from two accounts, plus one unrelated post.
    rows = [
        ("1", "ann", "evalbaiting season again, every chart starts at 80%"),
        ("2", "bob", "stop evalbaiting and show me real user tasks"),
        ("3", "cat", "retrieval is still 80% of the work"),
    ]
    for post_id, author, text in rows:
        conn.execute(
            "INSERT INTO posts VALUES ('x', ?, ?, ?, '2020-01-01', ?, 't', '2026-11-14', 'c', 'q')",
            (post_id, author, author, text),
        )
    db.save_candidate(conn, TERM, "new word", date(2026, 11, 14), [])
    return conn


@pytest.fixture
def blocklist(tmp_path: Path) -> re.Pattern:
    from slangking.safety import load_blocklist

    path = tmp_path / "blocklist.txt"
    path.write_text("badword\n")
    return load_blocklist(path)


def _conclude(numbers=(1, 2), confidence=0.8):
    return FakeLLM(
        lambda _: Investigation(
            meaning="gaming benchmarks for hype",
            usage="verb, critical tone",
            example_numbers=list(numbers),
            confidence=confidence,
            evidence_note="2 posts from 2 accounts",
        )
    )


def _run(conn, blocklist, agent, conclude=None, budget=40, rounds=5, steps=None):
    models = Models(agent=agent, conclude=conclude or _conclude(), provider="fake", name="fake")
    bluesky = BudgetGuard(MockSource("bluesky"), conn, 1000, 0.0)
    on_step = (lambda node, update: steps.append(node)) if steps is not None else None
    return investigate(conn, TERM, DAY, models, bluesky, blocklist, budget, rounds, on_step)


def test_agent_loop_runs_tools_then_concludes(conn, blocklist) -> None:
    agent = ScriptedAgentLLM(
        [tool_call("get_history", term=TERM)],
        [tool_call("search_stored_posts", term=TERM, limit=10)],
        "Clear enough: it means gaming benchmarks.",
    )
    steps: list[str] = []
    inv = _run(conn, blocklist, agent, steps=steps)
    assert steps == ["agent", "tools", "agent", "tools", "agent", "conclude"]
    assert inv.investigation.meaning == "gaming benchmarks for hype"
    row = conn.execute("SELECT * FROM investigations").fetchone()
    assert row["posts_read"] == 2 and row["tool_rounds"] == 3
    assert json.loads(row["example_posts"]) == ["x:1", "x:2"]
    assert {r["purpose"] for r in conn.execute("SELECT purpose FROM llm_calls")} == {
        "investigator",
        "conclude",
    }


def test_loop_stops_when_budget_runs_out(conn, blocklist) -> None:
    search = [tool_call("search_stored_posts", term=TERM, limit=10)]
    agent = ScriptedAgentLLM(search, search, search, search)
    steps: list[str] = []
    _run(conn, blocklist, agent, budget=1, steps=steps)
    # Budget is 1 post: one search uses it up, then code stops the loop (no extra LLM turn).
    assert steps == ["agent", "tools", "conclude"]


def test_loop_stops_at_max_rounds(conn, blocklist) -> None:
    history = [tool_call("get_history", term=TERM)]  # free tool: budget never runs out
    agent = ScriptedAgentLLM(*[history] * 10)
    _run(conn, blocklist, agent, rounds=3)
    assert agent.calls == 3


def test_nothing_read_means_no_conclusion(conn, blocklist) -> None:
    inv = _run(conn, blocklist, ScriptedAgentLLM("I know this word already."))
    assert inv is None
    assert conn.execute("SELECT COUNT(*) FROM investigations").fetchone()[0] == 0


def test_example_numbers_out_of_range_are_ignored(conn, blocklist) -> None:
    agent = ScriptedAgentLLM([tool_call("search_stored_posts", term=TERM, limit=10)])
    _run(conn, blocklist, agent, conclude=_conclude(numbers=(2, 7, 0)))
    row = conn.execute("SELECT example_posts FROM investigations").fetchone()
    assert json.loads(row[0]) == ["x:2"]


def test_x_replies_are_not_available(conn, blocklist) -> None:
    agent = ScriptedAgentLLM(
        [tool_call("search_stored_posts", term=TERM, limit=1)],
        [tool_call("get_replies", post_id="x:1")],
    )
    models = Models(agent=agent, conclude=_conclude(), provider="fake", name="fake")
    bluesky = BudgetGuard(MockSource("bluesky"), conn, 1000, 0.0)
    results: list[str] = []

    def on_step(node, update):
        if node == "tools":
            results.extend(m.text for m in update["messages"])

    investigate(conn, TERM, DAY, models, bluesky, blocklist, 40, 5, on_step)
    assert results[-1] == "Replies to X posts are not available yet (no X budget)."


def test_bluesky_search_saves_posts_and_logs_usage(conn, blocklist) -> None:
    agent = ScriptedAgentLLM([tool_call("search_bluesky", term=TERM, questions=False)])
    _run(conn, blocklist, agent)
    saved = conn.execute("SELECT COUNT(*) FROM posts WHERE community = 'investigator'").fetchone()[
        0
    ]
    assert saved > 0
    assert db.posts_read(conn, DAY, platform="bluesky", community="investigator") == saved


def test_example_posts_must_pass_the_word_list(conn, blocklist) -> None:
    conn.execute("UPDATE posts SET text = text || ' badword' WHERE id = '1'")
    agent = ScriptedAgentLLM([tool_call("search_stored_posts", term=TERM, limit=10)])
    _run(conn, blocklist, agent)
    row = conn.execute("SELECT example_posts FROM investigations").fetchone()
    assert json.loads(row[0]) == ["x:2"]


def test_parallel_tool_calls_share_the_db_safely(conn, blocklist) -> None:
    # The LLM may ask for several tools in one turn; ToolNode runs them in threads.
    # Regression test: this crashed with "sqlite3.InterfaceError: bad parameter".
    many = [tool_call("search_bluesky", term=TERM, questions=q) for q in (True, False)] * 4
    agent = ScriptedAgentLLM(many, many)
    _run(conn, blocklist, agent)
    assert conn.execute("SELECT COUNT(*) FROM investigations").fetchone()[0] == 1


def test_stored_search_separates_usage_from_questions(conn, blocklist) -> None:
    conn.execute(
        "INSERT INTO posts VALUES ('x', '9', 'dan', 'dan', '2020-01-01',"
        " 'what does evalbaiting mean??', 't', '2026-11-14', 'c', 'q')"
    )
    results: list[str] = []

    def on_step(node, update):
        if node == "tools":
            results.extend(m.text for m in update["messages"])

    agent = ScriptedAgentLLM(
        [tool_call("search_stored_posts", term=TERM, kind="usage")],
        [tool_call("search_stored_posts", term=TERM, kind="questions")],
        [tool_call("search_stored_posts", term=TERM, kind="usage")],  # nothing new left
    )
    models = Models(agent=agent, conclude=_conclude(), provider="fake", name="fake")
    bluesky = BudgetGuard(MockSource("bluesky"), conn, 1000, 0.0)
    investigate(conn, TERM, DAY, models, bluesky, blocklist, 40, 5, on_step)
    usage, questions, again = results
    assert usage.startswith("2 new posts") and "what does" not in usage
    assert questions.startswith("1 new posts") and "what does evalbaiting mean" in questions
    assert again.startswith("0 new posts")  # already-seen posts aren't returned twice


def test_is_question() -> None:
    from slangking.investigator_tools import is_question

    assert is_question('who started saying "context goblin"??')
    assert not is_question("I'm a total context goblin")
