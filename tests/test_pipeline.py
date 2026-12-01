"""investigate -> verify -> route, and the one targeted re-check."""

import threading
from datetime import date

from fakes import FakeLLM, JudgeLLM, ScriptedAgentLLM, tool_call
from test_verifier import BLOCK, _conn

from slangking import db
from slangking.agent_loop import Models
from slangking.budget import BudgetGuard
from slangking.config import Settings
from slangking.lookups import Lookups, MockArxiv, MockEntities, MockWeb
from slangking.pipeline import PipelineKit, run_pipeline
from slangking.schemas import Investigation, VerifierDecision
from slangking.sources.mock import MockSource

DAY = date(2026, 11, 15)


class Investigator:
    """Each run: one stored-posts search, then done. Records the conversation it was given."""

    def __init__(self, term: str):
        self.term = term
        self.conversations: list[list] = []

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        last_human = max(i for i, m in enumerate(messages) if m.type == "human")
        if not any(m.type == "tool" for m in messages[last_human:]):
            self.conversations.append(messages[1:])  # without the system prompt
            call = tool_call("search_stored_posts", term=self.term, limit=5)
            return ScriptedAgentLLM([call]).invoke(messages)
        return ScriptedAgentLLM("done").invoke(messages)


def investigation(meaning: str):
    return FakeLLM(lambda _: Investigation(meaning=meaning, usage="noun", example_numbers=[1],
                                           confidence=0.6, evidence_note="posts"))  # fmt: skip


def _run(term, decisions, meaning="wordy models", accounts=20, per_account=1):
    conn = _conn(term, accounts, per_account)
    lock = threading.Lock()
    judge = JudgeLLM(decision=list(decisions))
    investigator = Investigator(term)
    kit = PipelineKit(
        conn=conn,
        settings=Settings(_env_file=None),
        investigator=Models(investigator, investigation(meaning), "f", "f"),
        verifier=Models(ScriptedAgentLLM(), judge, "f", "f"),
        bluesky=BudgetGuard(MockSource("bluesky"), conn, 1000, 0.0),
        blocklist=BLOCK,
        lookups=Lookups(conn, MockWeb(judge), MockEntities(), MockArxiv(), 7, lock),
        lock=lock,
    )
    return run_pipeline(kit, term, DAY), conn, investigator


ACCEPT = VerifierDecision(verdict="accept", reason="all checks fine")
DISPUTE = VerifierDecision(verdict="disputed", reason="mixed")
RECHECK = VerifierDecision(verdict="disputed", reason="two meanings?",
                           reinvestigate_request="check which meaning dominates")  # fmt: skip


def _status(conn, term):
    return conn.execute(
        "SELECT status, status_reason FROM terms WHERE term = ?", (term,)
    ).fetchone()


def test_accept_routes_to_accepted() -> None:
    outcome, conn, _ = _run("yapflation", [ACCEPT])
    assert outcome == "accepted" and _status(conn, "yapflation")["status"] == "accepted"


def test_reject_routes_to_discarded_with_reason() -> None:
    outcome, conn, _ = _run("tensored", [ACCEPT], accounts=3, per_account=5)
    status = _status(conn, "tensored")
    assert outcome == "discarded" and status["status_reason"].startswith("account_concentration")


def test_disputed_routes_to_watchlist() -> None:
    outcome, conn, _ = _run("ghost prompt", [DISPUTE])
    assert outcome == "watchlist"


def test_unsafe_term_is_removed_from_public_tables() -> None:
    outcome, conn, _ = _run("yapflation", [ACCEPT], meaning="a badword thing")
    assert outcome == "removed"
    assert db.known_terms(conn) == set() and db.investigated_terms(conn) == set()
    assert db.blocked_terms(conn) == {"yapflation"}


def test_recheck_continues_the_investigators_conversation() -> None:
    outcome, conn, investigator = _run("ghost prompt", [RECHECK, ACCEPT])
    assert outcome == "accepted"
    first, second = investigator.conversations
    assert len(second) > len(first)  # the re-check sees its earlier messages...
    assert "check which meaning dominates" in second[-1].content  # ...plus the request
    assert conn.execute("SELECT COUNT(*) FROM verifications").fetchone()[0] == 2


def test_second_recheck_request_becomes_disputed() -> None:
    outcome, conn, investigator = _run("ghost prompt", [RECHECK, RECHECK])
    assert outcome == "watchlist" and len(investigator.conversations) == 2  # max 1 re-check
    assert _status(conn, "ghost prompt")["status_reason"].startswith("Re-check limit reached")
