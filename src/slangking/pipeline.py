"""Per term: investigate -> verify -> route. A small LangGraph graph connecting the agents.

    START -> investigate -> verify -> route?
                  ^                   |-- accept   -> status accepted  (next: scoring)
                  |                   |-- reject   -> status discarded (reason saved)
                  |                   |-- disputed -> status watchlist (low confidence)
                  +-- reinvestigate_request, re-checks left (default max 1)
                      (the Investigator continues its own conversation; the Verifier
                       starts clean again on the new report)

A request when no re-checks are left becomes disputed. An unsafe term (moderation fail)
is removed from every public table.
"""

import re
import sqlite3
import threading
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
from slangking.lookups import Lookups
from slangking.schemas import VerifierResult
from slangking.verifier import Report, VerifierKit, verify

STATUS = {"accept": "accepted", "reject": "discarded", "disputed": "watchlist"}
OnStep = Callable[[str, str, dict], None]  # (who, node, update), for live traces


@dataclass
class PipelineKit:
    conn: sqlite3.Connection
    settings: Settings
    investigator: Models
    verifier: Models
    bluesky: BudgetGuard
    blocklist: re.Pattern
    lookups: Lookups
    lock: threading.Lock  # the one DB lock (shared with lookups)


class PipelineState(TypedDict, total=False):
    claim: Investigated | None
    result: VerifierResult | None
    rechecks: int
    outcome: str  # accepted | discarded | watchlist | removed | no_evidence


def run_pipeline(kit: PipelineKit, term: str, day: date, on_step: OnStep | None = None) -> str:
    s = kit.settings

    def trace(who: str):
        return (lambda node, update: on_step(who, node, update)) if on_step else None

    def investigate_node(state: PipelineState) -> dict:
        previous, result = state.get("claim"), state.get("result")
        who = f"investigator recheck {state['rechecks']}" if previous else "investigator"
        claim = investigate(
            kit.conn, term, day, kit.investigator, kit.bluesky, kit.blocklist,
            posts_budget=s.investigator_posts_per_term, max_rounds=s.investigator_max_rounds,
            on_step=trace(who), recheck_of=previous,
            recheck_request=result.reinvestigate_request if result else "",
        )  # fmt: skip
        if claim is None:
            return {"claim": previous, "outcome": "no_evidence"}
        return {"claim": claim}

    def verify_node(state: PipelineState) -> dict:
        claim = state["claim"]
        report = Report(  # the clean context: no messages, no reasoning
            term=term,
            meaning=claim.investigation.meaning,
            confidence=claim.investigation.confidence,
            evidence_ids=claim.evidence_ids,
            example_texts=[p["text"] for p in claim.examples],
        )
        verifier = VerifierKit(
            kit.conn, s, kit.verifier, kit.bluesky, kit.blocklist, kit.lookups, kit.lock
        )
        result = verify(verifier, report, day, trace("verifier"))
        return {"result": result}

    def after_investigate(state: PipelineState) -> str:
        if state.get("outcome") != "no_evidence":
            return "verify"
        # Nothing found. First run: stop (the term is retried another day). A re-check that
        # found nothing: route the earlier result, whose open request makes it disputed.
        return "route" if state.get("result") else END

    def after_verify(state: PipelineState) -> str:
        result = state["result"]
        if result.reinvestigate_request and state["rechecks"] < s.reinvestigate_max:
            return "recheck"
        return "route"

    def recheck_node(state: PipelineState) -> dict:
        return {"rechecks": state["rechecks"] + 1, "outcome": ""}

    def route_node(state: PipelineState) -> dict:
        result = state["result"]
        verdict, reason = result.verdict, result.reason
        if result.reinvestigate_request:  # a request with no re-checks left
            verdict, reason = "disputed", f"Re-check limit reached: {result.reinvestigate_request}"
        moderation = next((c for c in result.checks if c.name == "moderation_check"), None)
        if moderation and moderation.effect == "fatal":
            db.log_safety_check(kit.conn, term, True, "other", reason, "verifier",
                                datetime.now(UTC).isoformat())  # fmt: skip
            db.remove_term(kit.conn, term)
            return {"outcome": "removed"}
        db.set_status(kit.conn, term, STATUS[verdict], reason, day)
        return {"outcome": STATUS[verdict]}

    g = StateGraph(PipelineState)
    g.add_node("investigate", investigate_node)
    g.add_node("verify", verify_node)
    g.add_node("recheck", recheck_node)
    g.add_node("route", route_node)
    g.add_edge(START, "investigate")
    g.add_conditional_edges("investigate", after_investigate, ["verify", "route", END])
    g.add_conditional_edges("verify", after_verify, ["recheck", "route"])
    g.add_edge("recheck", "investigate")
    g.add_edge("route", END)
    final = g.compile().invoke({"rechecks": 0})
    return final.get("outcome", "no_evidence")
