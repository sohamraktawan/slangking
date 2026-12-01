"""The Investigator <-> Skeptic debate, with scripted fakes."""

from datetime import date
from pathlib import Path

import pytest
from fakes import FakeLLM, ScriptedAgentLLM, tool_call

from slangking import db
from slangking.agent_loop import Models
from slangking.budget import BudgetGuard
from slangking.config import Settings
from slangking.mainstream import MockMainstream
from slangking.review import ReviewKit, run_review
from slangking.safety import load_blocklist
from slangking.schemas import Investigation, SkepticVerdict
from slangking.sources.mock import MockSource

DAY = date(2026, 11, 15)
TERM = "evalbaiting"


class Investigator:
    """Each run: one stored-posts search, then done. Records its first message."""

    def __init__(self):
        self.first_messages: list[str] = []

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        if not any(getattr(m, "type", "") == "tool" for m in messages):
            self.first_messages.append(messages[1].content)
            return ScriptedAgentLLM([tool_call("search_stored_posts", term=TERM)]).invoke(messages)
        return ScriptedAgentLLM("done").invoke(messages)


def investigation(_: str) -> Investigation:
    return Investigation(
        meaning="gaming benchmarks", usage="verb", example_numbers=[1], confidence=0.6,
        evidence_note="2 posts",
    )  # fmt: skip


def skeptic_says(*verdicts: SkepticVerdict) -> FakeLLM:
    queue = list(verdicts)
    return FakeLLM(lambda _: queue.pop(0))


PASS = SkepticVerdict(decision="pass", reason="none", explanation="ok")
REJECT = SkepticVerdict(decision="reject", reason="one_person", explanation="1 account")
CHALLENGE = SkepticVerdict(
    decision="challenge", reason="no_agreed_meaning", explanation="?", objection="check X"
)


@pytest.fixture
def conn():
    conn = db.connect(":memory:")
    for post_id, text in (("1", "stop evalbaiting"), ("2", "evalbaiting season")):
        conn.execute(
            "INSERT INTO posts VALUES ('x', ?, 'a', 'a', '2020-01-01T00:00:00+00:00', ?,"
            " '2026-11-15T00:00:00+00:00', '2026-11-15', 'c', 'q')",
            (post_id, text),
        )
    db.save_candidate(conn, TERM, "new", DAY, [])
    return conn


def _review(conn, tmp_path: Path, skeptic_conclude: FakeLLM):
    blocklist = tmp_path / "b.txt"
    blocklist.write_text("badword\n")
    investigator = Investigator()
    skeptic_agent = ScriptedAgentLLM(*["done"] * 10)  # skeptic loop: straight to conclude
    kit = ReviewKit(
        conn,
        Settings(_env_file=None),
        Models(investigator, FakeLLM(investigation), "fake", "fake"),
        Models(skeptic_agent, skeptic_conclude, "fake", "fake"),
        BudgetGuard(MockSource("bluesky"), conn, 1000, 0.0),
        load_blocklist(blocklist),
        MockMainstream(),
    )
    return run_review(kit, TERM, DAY), investigator


def test_pass_ends_after_one_round(conn, tmp_path) -> None:
    outcome, investigator = _review(conn, tmp_path, skeptic_says(PASS))
    assert outcome == "passed" and len(investigator.first_messages) == 1
    assert [r["decision"] for r in db.debate_for(conn, TERM)] == ["pass"]


def test_reject_ends_immediately(conn, tmp_path) -> None:
    outcome, investigator = _review(conn, tmp_path, skeptic_says(REJECT))
    assert outcome == "rejected" and len(investigator.first_messages) == 1
    assert db.latest_verdicts(conn)[TERM]["reason"] == "one_person"


def test_challenge_sends_the_objection_back(conn, tmp_path) -> None:
    outcome, investigator = _review(conn, tmp_path, skeptic_says(CHALLENGE, PASS))
    assert outcome == "passed"
    assert len(investigator.first_messages) == 2
    assert "Objection: check X" in investigator.first_messages[1]
    assert "Previous meaning: gaming benchmarks" in investigator.first_messages[1]
    assert [r["outcome"] for r in db.debate_for(conn, TERM)] == ["challenged", "passed"]


def test_three_challenges_is_unresolved(conn, tmp_path) -> None:
    outcome, investigator = _review(conn, tmp_path, skeptic_says(CHALLENGE, CHALLENGE, CHALLENGE))
    assert outcome == "unresolved" and len(investigator.first_messages) == 3
    rounds = [(r["round"], r["outcome"]) for r in db.debate_for(conn, TERM)]
    assert rounds == [(1, "challenged"), (2, "challenged"), (3, "unresolved")]


def test_unreadable_verdict_never_passes(conn, tmp_path) -> None:
    outcome, _ = _review(conn, tmp_path, FakeLLM(lambda _: None))
    assert outcome == "unresolved"
