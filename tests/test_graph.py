"""The whole daily graph on mock data, with fake LLMs."""

import re
from datetime import date
from pathlib import Path

from fakes import FakeLLM, ScriptedAgentLLM, tool_call

from slangking import db
from slangking.agent_loop import Models
from slangking.budget import BudgetGuard
from slangking.communities import load_communities
from slangking.config import Settings
from slangking.graph import Context, build_graph
from slangking.mainstream import MockMainstream
from slangking.safety import load_blocklist
from slangking.schemas import (
    Investigation,
    SafetyOutput,
    SafetyVerdict,
    ScoutOutput,
    ScoutTerm,
    SkepticVerdict,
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


class SkepticPerTerm:
    """Each term's skeptic: checks author info once, then done."""

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        term = re.search(r'Term: "(.+?)"', messages[1].content).group(1)
        done = any(getattr(m, "type", "") == "tool" for m in messages)
        script = "done" if done else [tool_call("get_author_info", term=term)]
        return ScriptedAgentLLM(script).invoke(messages)


def fake_verdict(prompt: str) -> SkepticVerdict:
    """Passes context goblin, rejects evalbaiting (just to see both outcomes)."""
    if '"context goblin"' in prompt:
        return SkepticVerdict(decision="pass", reason="none", explanation="fine")
    return SkepticVerdict(decision="reject", reason="one_person", explanation="one account")


def fake_conclude(_: str) -> Investigation:
    return Investigation(
        meaning="m", usage="u", example_numbers=[1], confidence=0.7, evidence_note="e"
    )


def _context(conn, blocklist: Path, settings: Settings) -> Context:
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
        skeptic=Models(SkepticPerTerm(), FakeLLM(fake_verdict), "fake", "fake"),
        checker=MockMainstream(),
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
    assert state["reviewed"] == {"context goblin": "passed", "evalbaiting": "rejected"}
    assert db.investigated_terms(conn) == {"context goblin", "evalbaiting"}
    verdicts = db.latest_verdicts(conn)
    assert verdicts["evalbaiting"]["reason"] == "one_person"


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


def test_enough_evidence() -> None:
    from slangking.graph import enough_evidence

    s = Settings(_env_file=None, review_min_days=3, review_min_accounts=5)
    assert enough_evidence({"days_seen": 3, "accounts": 5}, s)
    assert not enough_evidence({"days_seen": 2, "accounts": 50}, s)
    assert not enough_evidence({"days_seen": 9, "accounts": 2}, s)  # e.g. one person + alt
