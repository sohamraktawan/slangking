"""The Verifier: grounded checks, code rules, budget, modes, logging, registry."""

import re
import threading
from datetime import date

import pytest
from fakes import JudgeLLM, ScriptedAgentLLM, tool_call

from slangking import db
from slangking.agent_loop import Models
from slangking.budget import BudgetGuard
from slangking.config import Settings
from slangking.lookups import Lookups, MockArxiv, MockEntities, MockWeb
from slangking.schemas import Check, VerifierDecision
from slangking.sources.mock import MockSource
from slangking.verifier import Report, VerifierKit, apply_rules, verify
from slangking.verifier_tools import (
    REGISTRY,
    ToolArgs,
    VerifierBudget,
    VerifierTool,
    VerifyContext,
    as_langchain_tools,
    run_tool,
)

DAY = date(2026, 11, 15)
BLOCK = re.compile(r"(?<!\w)badword(?!\w)", re.I)


def _conn(term: str, accounts: int = 20, per_account: int = 1):
    conn = db.connect(":memory:")
    i = 0
    for a in range(accounts):
        for _ in range(per_account):
            i += 1
            conn.execute(
                "INSERT INTO posts VALUES ('x', ?, ?, ?, '2020-01-01T00:00:00+00:00', ?,"
                " '2026-11-15T00:00:00+00:00', '2026-11-15', 'c', 'q')",
                (str(i), f"acct{a}", f"acct{a}", f"so much {term} today #{i}"),
            )
    db.save_candidate(conn, term, "new", DAY, [])
    return conn


def _kit(conn, agent, judge=None, **settings) -> VerifierKit:
    lock = threading.Lock()
    judge = judge or JudgeLLM()
    lookups = Lookups(conn, MockWeb(judge), MockEntities(), MockArxiv(), 7, lock)
    return VerifierKit(
        conn,
        Settings(_env_file=None, **settings),
        Models(agent, judge, "fake", "fake"),
        BudgetGuard(MockSource("bluesky"), conn, 1000, 0.0),
        BLOCK,
        lookups,
        lock,
    )


def _report(term: str, meaning: str = "wordy models", evidence=("x:1", "x:2")) -> Report:
    return Report(term, meaning, 0.7, list(evidence), ["an example post"])


ALL_TOOLS = [
    [tool_call(n, why=f"check {n}") for n in ("web_search", "entity_lookup", "arxiv_search")],
    [tool_call("fresh_sample", why="new posts")],
    [tool_call("meaning_fit_judge", why="does the meaning fit")],
]


def test_unsafe_claim_is_rejected_before_any_tool() -> None:
    conn = _conn("yapflation")
    agent = ScriptedAgentLLM(*ALL_TOOLS)
    result = verify(_kit(conn, agent), _report("yapflation", "a badword thing"), DAY)
    assert result.verdict == "reject" and result.reason.startswith("moderation_check")
    assert [c.name for c in result.checks] == ["moderation_check", "account_concentration"]
    assert agent.calls == 0  # no tool calls, no LLM


def test_concentration_rejects_before_any_tool() -> None:
    conn = _conn("tensored", accounts=3, per_account=5)
    agent = ScriptedAgentLLM(*ALL_TOOLS)
    result = verify(_kit(conn, agent), _report("tensored"), DAY)
    assert result.verdict == "reject" and result.reason.startswith("account_concentration")
    assert agent.calls == 0


def test_accept_with_all_tools_grounded_and_logged() -> None:
    conn = _conn("yapflation")
    result = verify(_kit(conn, ScriptedAgentLLM(*ALL_TOOLS)), _report("yapflation"), DAY)
    assert result.verdict == "accept"
    names = [c.name for c in result.checks]
    assert names[:2] == ["moderation_check", "account_concentration"]
    assert set(names[2:]) == {t.name for t in REGISTRY}
    assert all(c.evidence for c in result.checks)  # every check is grounded
    v = db.latest_verifications(conn)["yapflation"]
    calls = db.tool_calls_for(conn, v["id"])
    assert v["tool_calls"] == 5 and len(calls) == 5
    assert {c["why"] for c in calls} >= {"check web_search", "new posts"}


def test_codename_rejected_by_entity_lookup_even_if_llm_says_accept() -> None:
    conn = _conn("orca-9")
    agent = ScriptedAgentLLM([tool_call("entity_lookup", why="name?")])
    result = verify(_kit(conn, agent), _report("orca-9"), DAY)
    assert result.verdict == "reject" and result.reason.startswith("entity_lookup")


def test_jargon_rejected_by_arxiv() -> None:
    conn = _conn("sparse grafting")
    agent = ScriptedAgentLLM([tool_call("arxiv_search", why="jargon?")])
    result = verify(_kit(conn, agent), _report("sparse grafting"), DAY)
    assert result.verdict == "reject"
    arxiv = next(c for c in result.checks if c.name == "arxiv_search")
    assert (
        arxiv.measured == 40 and arxiv.effect == "fatal" and arxiv.evidence[0].startswith("arXiv:")
    )


def test_pages_about_another_meaning_do_not_count() -> None:
    conn = _conn("rizz")
    agent = ScriptedAgentLLM([tool_call("web_search", why="explained already?")])
    judge = JudgeLLM(same_meaning=False)
    result = verify(_kit(conn, agent, judge), _report("rizz", "something else"), DAY)
    web = next(c for c in result.checks if c.name == "web_search")
    assert web.measured == 0 and web.effect == "ok" and "different meaning" in web.note


def test_mixed_meaning_fit_is_disputed() -> None:
    conn = _conn("ghost prompt")
    judge = JudgeLLM(fits=0.5, decision=VerifierDecision(verdict="disputed", reason="half fit"))
    result = verify(
        _kit(conn, ScriptedAgentLLM(*ALL_TOOLS[1:]), judge), _report("ghost prompt"), DAY
    )
    fit = next(c for c in result.checks if c.name == "meaning_fit_judge")
    assert fit.measured == 0.5 and result.verdict == "disputed"


def test_fresh_sample_skips_posts_the_investigator_saw() -> None:
    conn = _conn("yapflation", accounts=8)
    agent = ScriptedAgentLLM([tool_call("fresh_sample", why="new posts")])
    seen = [f"x:{i}" for i in range(1, 6)]
    result = verify(_kit(conn, agent), _report("yapflation", evidence=seen), DAY)
    fresh = next(c for c in result.checks if c.name == "fresh_sample")
    assert not set(fresh.evidence) & set(seen)
    assert {"x:6", "x:7", "x:8"} <= set(fresh.evidence)


def test_check_without_evidence_is_discarded() -> None:
    conn = _conn("yapflation")
    agent = ScriptedAgentLLM([tool_call("meaning_fit_judge", why="too early")])  # no fresh posts
    result = verify(_kit(conn, agent), _report("yapflation"), DAY)
    assert "meaning_fit_judge" not in [c.name for c in result.checks]
    v = db.latest_verifications(conn)["yapflation"]
    assert db.tool_calls_for(conn, v["id"])[0]["tool"] == "meaning_fit_judge"  # still logged


def test_tool_call_budget_is_enforced_even_in_parallel() -> None:
    conn = _conn("yapflation")
    agent = ScriptedAgentLLM(ALL_TOOLS[0] + ALL_TOOLS[1])  # 4 tools in one turn
    result = verify(_kit(conn, agent, verifier_max_tool_calls=2), _report("yapflation"), DAY)
    v = db.latest_verifications(conn)["yapflation"]
    assert v["tool_calls"] == 2 and len(result.checks) == 2 + 2
    assert agent.calls == 1  # budget gone: the loop stops


def test_cost_budget_stops_the_loop() -> None:
    conn = _conn("yapflation")
    agent = ScriptedAgentLLM(*ALL_TOOLS)
    verify(_kit(conn, agent, verifier_max_cost_usd=0.0000001), _report("yapflation"), DAY)
    assert agent.calls == 1  # first LLM turn already used the whole cost budget


def test_fixed_mode_runs_tools_in_order_with_early_exit() -> None:
    conn = _conn("orca-9")
    agent = ScriptedAgentLLM()
    result = verify(_kit(conn, agent, verifier_mode="fixed"), _report("orca-9"), DAY)
    assert [c.name for c in result.checks][2:] == ["entity_lookup"]  # fatal -> stop
    assert result.verdict == "reject" and agent.calls == 0


def test_none_mode_accepts_without_checks() -> None:
    conn = _conn("orca-9")
    result = verify(_kit(conn, ScriptedAgentLLM(), verifier_mode="none"), _report("orca-9"), DAY)
    assert result.verdict == "accept" and result.checks == []


def _check(effect: str) -> Check:
    return Check(name="c", measured=1, threshold="t", evidence=["e"], effect=effect)


@pytest.mark.parametrize(
    ("decision", "checks", "expected"),
    [
        ("accept", [_check("fatal")], "reject"),  # fatal always wins
        ("reject", [_check("ok")], "disputed"),  # rejection without grounds
        ("reject", [_check("weakening")], "reject"),
        ("accept", [_check("weakening")], "accept"),
        (None, [_check("ok")], "disputed"),  # unreadable decision
    ],
)
def test_code_rules(decision, checks, expected) -> None:
    d = VerifierDecision(verdict=decision, reason="r") if decision else None
    assert apply_rules(d, checks).verdict == expected


def test_new_tool_needs_only_a_registry_entry() -> None:
    def always_ok(ctx, args):
        from slangking.lookups import Usage

        return Check(name="dummy", measured=1, threshold="-", evidence=["e"], effect="ok"), Usage()

    dummy = VerifierTool("dummy_check", "A test tool.", always_ok)
    ctx = VerifyContext(
        db.connect(":memory:"), Settings(_env_file=None), "t", "m", DAY, set(), None, None, None,
        VerifierBudget(6, 1.0, (0.1, 0.5, 0.01)), threading.Lock(),
    )  # fmt: skip
    tools = as_langchain_tools(ctx, REGISTRY + [dummy])
    assert "dummy_check" in [t.name for t in tools]
    assert '"name":"dummy"' in run_tool(ctx, dummy, ToolArgs(why="test"))


def test_wikipedia_qualifiers_are_ignored_for_exact_matches() -> None:
    from slangking.verifier_tools import base_name

    assert base_name("Claude (AI)") == "claude"
    assert base_name("Orca-9") == "orca-9"
    assert base_name("Goblin Market") == "goblin market"


def test_two_competing_senses_weaken_meaning_consistency() -> None:
    conn = _conn("ghost prompt")
    judge = JudgeLLM(senses=["hidden injection", "unsent draft"])  # alternating: 10 / 10
    agent = ScriptedAgentLLM(*ALL_TOOLS[1:])
    result = verify(_kit(conn, agent, judge), _report("ghost prompt", "either of two"), DAY)
    fit = next(c for c in result.checks if c.name == "meaning_fit_judge")
    consistency = next(c for c in result.checks if c.name == "meaning_consistency")
    assert fit.measured == 1.0  # the two-sense claim "fits" every post...
    assert consistency.measured == 0.5 and consistency.effect == "weakening"  # ...but split
    assert consistency.evidence == ["hidden injection: 10 posts", "unsent draft: 10 posts"]


def test_posts_without_a_sense_count_against_consistency() -> None:
    from slangking.verifier_tools import meaning_consistency

    check = meaning_consistency(20, {i: "hidden injection" for i in range(1, 11)}, 0.7)
    assert check.measured == 0.5 and check.effect == "weakening"
    assert check.evidence[-1] == "no sense given: 10 posts"
