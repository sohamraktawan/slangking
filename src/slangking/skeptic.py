"""Skeptic: tries to prove the Investigator wrong.

Same agent loop as the Investigator (agent_loop.py), but its own prompt, its own tools
(skeptic_tools.py: author stats, usage per day, Bluesky, mainstream check) and its own
conclude step, which returns a SkepticVerdict: pass, reject (with a reason) or challenge
(with an objection the Investigator should answer).
"""

import sqlite3
from collections.abc import Callable
from datetime import date

from slangking.agent_loop import LoopState, Models, build_agent_loop, log_call, run_loop
from slangking.budget import BudgetGuard
from slangking.investigator import Investigated
from slangking.investigator_tools import Evidence
from slangking.llm import ask_structured
from slangking.mainstream import MainstreamChecker
from slangking.prompts import SKEPTIC_CONCLUDE_PROMPT, SKEPTIC_PROMPT
from slangking.schemas import SkepticVerdict
from slangking.skeptic_tools import make_skeptic_tools


def run_skeptic(
    conn: sqlite3.Connection,
    term: str,
    day: date,
    claim: Investigated,
    models: Models,
    bluesky: BudgetGuard,
    checker: MainstreamChecker,
    cache_days: int,
    posts_budget: int,
    max_rounds: int,
    on_step: Callable[[str, dict], None] | None = None,
) -> SkepticVerdict | None:
    """Judge the Investigator's claim. None if the verdict couldn't be read."""
    evidence = Evidence(posts_left=posts_budget)
    claim_text = _describe(claim)

    def conclude(state: LoopState) -> dict:
        findings = "\n\n".join(state.get("tool_texts", [])) or "(no tool results)"
        notes = state["messages"][-1].text or "(none)"
        prompt = (
            f'Term: "{term}"\n\nThe investigator claims:\n{claim_text}\n\n'
            f"Your tool results:\n{findings}\n\nYour notes: {notes}"
        )
        reply = ask_structured(models.conclude, SkepticVerdict, SKEPTIC_CONCLUDE_PROMPT, prompt)
        log_call(conn, models, "skeptic_conclude", reply.usage, reply.latency_ms)
        return {"result": {"verdict": reply.parsed}}

    graph = build_agent_loop(
        conn,
        models,
        make_skeptic_tools(conn, bluesky, evidence, day, checker, cache_days),
        evidence,
        max_rounds,
        SKEPTIC_PROMPT,
        "skeptic",
        _with_tool_texts(conclude),
    )
    first = (
        f'Term: "{term}". Today is {day}. The investigator claims:\n{claim_text}\n\n'
        f"Try to prove it wrong. Post budget: {posts_budget} posts; at most {max_rounds} "
        "tool rounds."
    )
    final = run_loop(graph, term, first, on_step)
    return _clean(final["result"].get("verdict"))


def _with_tool_texts(conclude: Callable[[LoopState], dict]) -> Callable[[LoopState], dict]:
    """Give conclude the text of every tool result in the conversation."""

    def wrapped(state: LoopState) -> dict:
        texts = [m.text for m in state["messages"] if getattr(m, "type", "") == "tool"]
        return conclude({**state, "tool_texts": texts})

    return wrapped


def _describe(claim: Investigated) -> str:
    inv = claim.investigation
    examples = "\n".join(f'  - "{p["text"]}"' for p in claim.examples[:3]) or "  (none)"
    return (
        f"- meaning: {inv.meaning}\n- usage: {inv.usage}\n- confidence: {inv.confidence:.2f}\n"
        f"- evidence: {inv.evidence_note}\n- examples:\n{examples}"
    )


def _clean(v: SkepticVerdict | None) -> SkepticVerdict | None:
    """Make the verdict consistent, so later code can rely on it."""
    if v is None:
        return None
    if v.decision == "pass":
        v.reason, v.objection = "none", ""
    elif v.decision == "reject" and v.reason == "none":
        v.reason = "not_slang"  # a rejection always has a reason
    elif v.decision == "challenge" and not v.objection:
        v.objection = v.explanation  # a challenge always says what to check
    return v
