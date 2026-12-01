"""The whole daily graph on mock data, with fake LLMs."""

import re
import threading
from datetime import date
from pathlib import Path

from fakes import FakeLLM, JudgeLLM, ScriptedAgentLLM, tool_call

from slangking import db
from slangking.agent_loop import Models
from slangking.budget import BudgetGuard
from slangking.communities import load_communities
from slangking.config import Settings
from slangking.graph import Context, build_graph
from slangking.lookups import Lookups, MockArxiv, MockEntities, MockWeb
from slangking.safety import load_blocklist
from slangking.schemas import (
    Investigation,
    SafetyOutput,
    SafetyVerdict,
    ScoutOutput,
    ScoutTerm,
)
from slangking.sources.mock import MockSource

DAY = date(2026, 11, 10)


def fake_scout(prompt: str) -> ScoutOutput:
    lines = re.findall(r"^\[(\d+)\] (.*)$", prompt, re.M)
    terms = []
    for term in ("context goblin", "evalbaiting", "gptcoin"):
        nums = [int(n) for n, text in lines if term in text.lower()]
        if nums:
            terms.append(ScoutTerm(term=term, why="new", post_numbers=nums))
    return ScoutOutput(terms=terms)


def fake_safety(prompt: str) -> SafetyOutput:
    terms = re.findall(r"^- (.+?)  \(examples", prompt, re.M)
    return SafetyOutput(
        verdicts=[
            SafetyVerdict(term=t, unsafe=(t == "gptcoin"), category="other", reason="test")
            for t in terms
        ]
    )


class AgentPerTerm:
    """Each term's investigation: one stored-posts search, then done."""

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        term = re.search(r'term "(.+?)"', messages[1].content).group(1)
        done = any(getattr(m, "type", "") == "tool" for m in messages)
        script = "done" if done else [tool_call("search_stored_posts", term=term, limit=5)]
        return ScriptedAgentLLM(script).invoke(messages)


def fake_conclude(_: str) -> Investigation:
    return Investigation(
        meaning="m", usage="u", example_numbers=[1], confidence=0.7, evidence_note="e"
    )


def _context(conn, blocklist: Path, settings: Settings) -> Context:
    lock, judge = threading.Lock(), JudgeLLM()
    return Context(
        conn=conn,
        settings=settings,
        scout_llm=FakeLLM(fake_scout),
        safety_llm=FakeLLM(fake_safety),
        x=BudgetGuard(MockSource("x"), conn, 1000, 0.0),
        bluesky=BudgetGuard(MockSource("bluesky"), conn, 1000, 0.0),
        communities=load_communities(Path("config/communities.yaml")),
        blocklist=load_blocklist(blocklist),
        investigator=Models(AgentPerTerm(), FakeLLM(fake_conclude), "fake", "fake"),
        verifier=Models(ScriptedAgentLLM(), judge, "fake", "fake"),
        lookups=Lookups(conn, MockWeb(judge), MockEntities(), MockArxiv(), 7, lock),
        lock=lock,
    )


def test_daily_graph_end_to_end(tmp_path: Path) -> None:
    conn = db.connect(":memory:")
    blocklist = tmp_path / "blocklist.txt"
    blocklist.write_text("badword\n")
    no_gate = Settings(_env_file=None, review_min_days=1, review_min_accounts=1)
    ctx = _context(conn, blocklist, no_gate)
    state = build_graph().invoke({"day": DAY}, context=ctx)

    assert sum(r.posts_read for r in state["collected"]) > 900
    assert set(state["kept"]) == {"context goblin", "evalbaiting"}
    assert state["blocked"] == ["gptcoin"]
    assert db.known_terms(conn) == {"context goblin", "evalbaiting"}  # blocked term not stored
    rows = db.candidates_seen_on(conn, DAY)
    assert {r["term"] for r in rows} == {"context goblin", "evalbaiting"}
    assert all(r["authors"] > 1 for r in rows)
    assert set(state["reviewed"]) == {"context goblin", "evalbaiting"}
    assert set(state["reviewed"].values()) <= {"accepted", "discarded", "watchlist"}
    assert db.investigated_terms(conn) == {"context goblin", "evalbaiting"}
    assert set(db.latest_verifications(conn)) == {"context goblin", "evalbaiting"}
    assert db.terms_with_status(conn, "candidate") == set()  # every reviewed term got routed


def test_only_new_terms_are_reviewed_and_capped(tmp_path: Path) -> None:
    conn = db.connect(":memory:")
    blocklist = tmp_path / "blocklist.txt"
    blocklist.write_text("badword\n")
    ctx = _context(
        conn,
        blocklist,
        Settings(_env_file=None, max_reviews_per_day=1, review_min_days=1, review_min_accounts=1),
    )
    first = build_graph().invoke({"day": DAY}, context=ctx)
    assert len(first["reviewed"]) == 1  # capped at 1 per day
    second = build_graph().invoke({"day": date(2026, 11, 11)}, context=ctx)
    assert len(second["reviewed"]) == 1
    assert first["reviewed"].keys() != second["reviewed"].keys()  # the other term


def test_new_terms_wait_for_evidence_before_the_debate(tmp_path: Path) -> None:
    conn = db.connect(":memory:")
    blocklist = tmp_path / "blocklist.txt"
    blocklist.write_text("badword\n")
    ctx = _context(conn, blocklist, Settings(_env_file=None))  # default: 3 days, 5 accounts
    state = build_graph().invoke({"day": DAY}, context=ctx)
    assert state["kept"] and state["reviewed"] == {}  # seen on 1 day only: nobody debated
    assert db.investigated_terms(conn) == set()


def test_gate_counts_only_accounts_outside_the_curated_list() -> None:
    from slangking.graph import enough_evidence

    conn = db.connect(":memory:")
    db.save_candidate(conn, "yapflation", "new", DAY, [])
    s = Settings(_env_file=None, review_min_days=1, review_min_accounts=3)

    def add(post_id: str, author: str, query: str) -> None:
        conn.execute(
            "INSERT INTO posts VALUES ('x', ?, ?, ?, '2020', 'yapflation again', 't',"
            " '2026-11-10', 'c', ?)",
            (post_id, author, author, query),
        )
        db.link_posts(conn, "yapflation", [{"platform": "x", "id": post_id}])

    for i, curated in enumerate(("mock_ai_founder", "mock_ai_memes", "mock_evals_nerd")):
        add(f"c{i}", curated, f"@{curated}")  # our curated accounts' timelines
    assert not enough_evidence(conn, "yapflation", DAY, s)  # 3 accounts, but all curated
    for i in range(3):
        add(f"s{i}", f"someone{i}", "LLM lang:en")  # found by searches
    assert enough_evidence(conn, "yapflation", DAY, s)
