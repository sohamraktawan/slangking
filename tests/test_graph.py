"""The whole daily graph on mock data, with fake LLMs."""

import re
from datetime import date
from pathlib import Path

from fakes import FakeLLM

from slangking import db
from slangking.budget import BudgetGuard
from slangking.communities import load_communities
from slangking.config import Settings
from slangking.graph import Context, build_graph
from slangking.safety import load_blocklist
from slangking.schemas import SafetyOutput, SafetyVerdict, ScoutOutput, ScoutTerm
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


def test_daily_graph_end_to_end(tmp_path: Path) -> None:
    conn = db.connect(":memory:")
    blocklist = tmp_path / "blocklist.txt"
    blocklist.write_text("badword\n")
    ctx = Context(
        conn=conn,
        settings=Settings(_env_file=None),
        scout_llm=FakeLLM(fake_scout),
        safety_llm=FakeLLM(fake_safety),
        x=BudgetGuard(MockSource("x"), conn, 1000, 0.0),
        bluesky=BudgetGuard(MockSource("bluesky"), conn, 1000, 0.0),
        communities=load_communities(Path("config/communities.yaml")),
        blocklist=load_blocklist(blocklist),
    )
    state = build_graph().invoke({"day": DAY}, context=ctx)

    assert sum(r.posts_read for r in state["collected"]) > 900
    assert set(state["kept"]) == {"context goblin", "evalbaiting"}
    assert state["blocked"] == ["gptcoin"]
    assert db.known_terms(conn) == {"context goblin", "evalbaiting"}  # blocked term not stored
    rows = db.candidates_seen_on(conn, DAY)
    assert {r["term"] for r in rows} == {"context goblin", "evalbaiting"}
    assert all(r["authors"] > 1 for r in rows)
