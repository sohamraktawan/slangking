"""The whole daily graph on mock data, with fake LLMs."""

import re
from datetime import date, timedelta
from pathlib import Path

from fakes import Env, FakeLLM, ScriptedAgentLLM, item_fields, scout_output, tool_call

from slangking import db
from slangking.agent_loop import Models
from slangking.communities import load_communities
from slangking.graph import Context, build_graph
from slangking.schemas import SafetyOutput, SafetyVerdict

DAY = date(2026, 11, 10)


def fake_scout(prompt: str):
    lines = re.findall(r"^\[(\d+)\] (.*)$", prompt, re.M)
    terms = []
    for term in ("context goblin", "evalbaiting", "gptcoin"):
        nums = [int(n) for n, text in lines if term in text.lower()]
        if nums:
            terms.append((term, nums))
    return scout_output(terms)


def fake_safety(prompt: str) -> SafetyOutput:
    terms = re.findall(r'^- term: "(.+?)"$', prompt, re.M)
    return SafetyOutput(
        verdicts=[
            SafetyVerdict(term=t, unsafe=(t == "gptcoin"), category="other", reason="test")
            for t in terms
        ]
    )


class FakeInvestigator(ScriptedAgentLLM):
    """Looks at post_history, then: context goblin rising, anything else too early."""

    def __init__(self, checklist):
        super().__init__()
        self.checklist = checklist

    def invoke(self, messages):
        term = re.search(r'Term: "(.+?)"', messages[1].content).group(1)
        if not any(getattr(m, "type", "") == "tool" for m in messages):
            self.script = [[tool_call("post_history", term=term)]]
        else:
            verdict = "rising" if term == "context goblin" else "too_early"
            self.script = [[tool_call("RisingVerdict", verdict=verdict, kind="new_slang",
                                      reason=f"{term} grows", confidence=0.8,
                                      recheck_in_days=1,
                                      **item_fields(self.checklist))]]  # fmt: skip
        return super().invoke(messages)


class FakeDecoder(ScriptedAgentLLM):
    """Searches X, then answers with the first post it saw as the example."""

    def invoke(self, messages):
        term = re.search(r'Work out what "(.+?)" means', messages[1].content).group(1)
        results = "\n".join(m.text for m in messages if getattr(m, "type", "") == "tool")
        if not results:
            self.script = [[tool_call("search_posts", term=term)]]
        else:
            ids = re.findall(r"\[(x:\w+)\]", results)[:1]
            self.script = [[tool_call("Decoding", meaning=f"meaning of {term}", usage="noun",
                                      who_uses_it="AI people",
                                      examples=[{"text": f"what a {term} moment",
                                                 "based_on": i} for i in ids],
                                      confidence=0.7, evidence_note="posts",
                                      safety="safe")]]  # fmt: skip
        return super().invoke(messages)


def _context(env: Env) -> Context:
    nothing = FakeLLM(lambda _: None)
    return Context(
        conn=env.conn,
        settings=env.settings,
        scout_llm=FakeLLM(fake_scout),
        safety_llm=FakeLLM(fake_safety),
        x=env.x,
        bluesky=env.bluesky,
        communities=load_communities(Path("config/communities.yaml")),
        blocklist=env.blocklist,
        investigator=Models(
            FakeInvestigator(env.investigator_checklist), nothing, "fake", "fake"
        ),  # fmt: skip
        decoder=Models(FakeDecoder(), nothing, "fake", "fake"),
        lookups=env.lookups,
        lock=env.lock,
        scout_checklist=env.scout_checklist,
        investigator_checklist=env.investigator_checklist,
    )


def test_daily_graph_end_to_end() -> None:
    env = Env()
    state = build_graph().invoke({"day": DAY}, context=_context(env))

    assert sum(r.posts_read for r in state["collected"]) > 900
    assert set(state["kept"]) == {"context goblin", "evalbaiting"}
    assert state["blocked"] == ["gptcoin"]
    assert db.known_terms(env.conn) == {"context goblin", "evalbaiting"}  # blocked: not stored
    assert db.term_row(env.conn, "context goblin")["scout_reason"].startswith("seen in ")
    assert state["investigated"] == {"context goblin": "rising", "evalbaiting": "too_early"}
    assert state["decoded"] == {"context goblin": "confidence 0.70"}
    assert state["published"] == {"context goblin": "published"}
    agents = [r["agent"] for r in db.checklist_runs(env.conn)]
    assert agents.count("investigator") == 2 and "scout" in agents  # every checklist logged
    [snap] = db.published_on(env.conn, DAY)
    assert snap["meaning"] == "meaning of context goblin" and snap["examples"]
    assert snap["signals"]["posts_per_day"]


def test_too_early_terms_come_back_and_published_ones_are_not_redone() -> None:
    env = Env()
    ctx = _context(env)
    build_graph().invoke({"day": DAY}, context=ctx)
    nxt = build_graph().invoke({"day": DAY + timedelta(days=1)}, context=ctx)
    assert nxt["investigated"] == {"evalbaiting": "too_early"}  # recheck due; goblin is done
    assert nxt["decoded"] == {}


def test_daily_caps() -> None:
    env = Env(max_investigations_per_day=1)
    state = build_graph().invoke({"day": DAY}, context=_context(env))
    assert len(state["investigated"]) == 1
