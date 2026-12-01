"""The debate: Investigator <-> Skeptic, up to MAX_DEBATE_ROUNDS rounds.

A LangGraph graph whose nodes each run a whole agent (each agent is its own graph):

    START -> investigate -> skeptic -> route?
                  ^                     |-- pass ----------------------> END (passed)
                  |                     |-- reject ---------------------> END (rejected)
                  +---- challenge, rounds left (objection sent back) <--+
                                        |-- challenge at the last round -> END (unresolved)

The route is plain code. Every Skeptic verdict is saved in `reviews`, so the whole
debate can be shown and evaluated later.
"""

import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from slangking import db
from slangking.agent_loop import Models
from slangking.budget import BudgetGuard
from slangking.config import Settings
from slangking.investigator import Investigated, investigate
from slangking.mainstream import MainstreamChecker
from slangking.schemas import SkepticVerdict
from slangking.skeptic import run_skeptic

OnStep = Callable[[str, str, dict], None]  # (who, node, update), for live traces


@dataclass
class ReviewKit:
    """Everything a debate needs besides the term and the day."""

    conn: sqlite3.Connection
    settings: Settings
    investigator: Models
    skeptic: Models
    bluesky: BudgetGuard
    blocklist: re.Pattern
    checker: MainstreamChecker


class ReviewState(TypedDict, total=False):
    term: str
    day: date
    round: int
    claim: Investigated | None  # the Investigator's latest answer
    verdict: SkepticVerdict | None  # the Skeptic's latest verdict
    outcome: str  # passed | rejected | challenged | unresolved | no_evidence


def run_review(kit: ReviewKit, term: str, day: date, on_step: OnStep | None = None) -> str:
    """Debate one term and return the outcome (passed, rejected, unresolved, no_evidence)."""
    s = kit.settings

    def trace(who: str) -> Callable[[str, dict], None] | None:
        return (lambda node, update: on_step(who, node, update)) if on_step else None

    def investigate_node(state: ReviewState) -> dict:
        r = state["round"] + 1
        previous = state["claim"].investigation if state.get("claim") else None
        verdict = state.get("verdict")
        claim = investigate(
            kit.conn,
            term,
            day,
            kit.investigator,
            kit.bluesky,
            kit.blocklist,
            posts_budget=s.investigator_posts_per_term,
            max_rounds=s.investigator_max_rounds,
            on_step=trace(f"investigator r{r}"),
            objection=verdict.objection if verdict else None,
            previous=previous,
        )
        if claim is None:
            return {"round": r, "claim": None, "outcome": "no_evidence"}
        return {"round": r, "claim": claim}

    def skeptic_node(state: ReviewState) -> dict:
        r = state["round"]
        verdict = run_skeptic(
            kit.conn,
            term,
            day,
            state["claim"],
            kit.skeptic,
            kit.bluesky,
            kit.checker,
            s.mainstream_cache_days,
            posts_budget=s.skeptic_posts_per_term,
            max_rounds=s.skeptic_max_rounds,
            on_step=trace(f"skeptic r{r}"),
        )
        if verdict is None:  # unreadable verdict: don't pass a term nobody checked
            verdict = SkepticVerdict(
                decision="challenge",
                reason="none",
                explanation="The skeptic's verdict could not be read.",
                objection="Re-check the meaning.",
            )
        outcome = {"pass": "passed", "reject": "rejected"}.get(verdict.decision, "challenged")
        if outcome == "challenged" and r >= s.max_debate_rounds:
            outcome = "unresolved"
        db.save_review(
            kit.conn,
            term=term,
            day=day,
            round=r,
            decision=verdict.decision,
            reason=verdict.reason,
            explanation=verdict.explanation,
            objection=verdict.objection,
            outcome=outcome,
            model=kit.skeptic.name,
            created_at=datetime.now(UTC).isoformat(),
        )
        return {"verdict": verdict, "outcome": outcome}

    def after_investigate(state: ReviewState) -> str:
        return END if state.get("outcome") == "no_evidence" else "skeptic"

    def after_skeptic(state: ReviewState) -> str:
        return "investigate" if state["outcome"] == "challenged" else END

    g = StateGraph(ReviewState)
    g.add_node("investigate", investigate_node)
    g.add_node("skeptic", skeptic_node)
    g.add_edge(START, "investigate")
    g.add_conditional_edges("investigate", after_investigate, ["skeptic", END])
    g.add_conditional_edges("skeptic", after_skeptic, ["investigate", END])
    final = g.compile().invoke({"term": term, "day": day, "round": 0})
    return final["outcome"]
