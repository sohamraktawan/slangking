"""The main daily graph (LangGraph).

    START -> collect -> scout -> safety -> investigate -> decode -> publish -> END

How LangGraph works here:
- State (DailyState): a dict that flows through the graph. Each node receives the
  current state and returns only the keys it wants to change; LangGraph merges them in.
- Context: things every node needs but that aren't "data of this run" (DB connection,
  LLMs, sources). Passed once at invoke(..., context=...) and read via runtime.context.
  Tests pass fakes here.
- Nodes are plain functions. Being in a graph doesn't make something an agent: collect,
  safety and publish are plain code, the Scout is one LLM step, and investigate / decode
  run an agent (its own small graph, agent_loop.py) per term. "Each agent is a subgraph;
  one main graph connects them."
"""

import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import date
from typing import TypedDict

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime

from slangking import db
from slangking.agent_loop import Models
from slangking.budget import BudgetGuard
from slangking.checklists import Checklist
from slangking.collector import CommunityResult, collect
from slangking.communities import Community
from slangking.config import Settings
from slangking.decoder import decode
from slangking.investigator import investigate
from slangking.lookups import Lookups
from slangking.publish import publish_term
from slangking.safety import filter_candidates
from slangking.scout import Candidate, run_scout


class DailyState(TypedDict, total=False):
    day: date  # input
    collected: list[CommunityResult]  # set by collect
    candidates: list[Candidate]  # set by scout
    kept: list[str]  # set by safety
    blocked: list[str]  # set by safety
    investigated: dict[str, str]  # term -> rising | too_early | not_rising | no answer
    decoded: dict[str, str]  # term -> confidence, or "no meaning"
    published: dict[str, str]  # term -> published | removed | not decoded


@dataclass
class Context:
    conn: sqlite3.Connection
    settings: Settings
    scout_llm: BaseChatModel
    safety_llm: BaseChatModel
    x: BudgetGuard
    bluesky: BudgetGuard
    communities: list[Community]
    blocklist: re.Pattern
    investigator: Models
    decoder: Models
    lookups: Lookups
    lock: threading.Lock  # the one DB lock (shared with lookups and the agents' tools)
    scout_checklist: Checklist
    investigator_checklist: Checklist


def collect_node(state: DailyState, runtime: Runtime[Context]) -> dict:
    ctx = runtime.context
    results = collect(ctx.conn, state["day"], ctx.communities, ctx.x, ctx.bluesky)
    return {"collected": results}


def scout_node(state: DailyState, runtime: Runtime[Context]) -> dict:
    ctx = runtime.context
    s = ctx.settings
    candidates = run_scout(
        ctx.conn,
        ctx.scout_llm,
        model=(s.llm_provider, s.model_name),
        day=state["day"],
        batch_size=s.scout_batch_size,
        max_candidates=s.max_candidates_per_day,
        checklist=ctx.scout_checklist,
        skip=db.blocked_terms(ctx.conn),  # never re-propose a blocked term
        known=db.known_terms(ctx.conn),  # reuse existing names for the same term
    )
    return {"candidates": candidates}


def safety_node(state: DailyState, runtime: Runtime[Context]) -> dict:
    ctx = runtime.context
    safety = ctx.settings.for_safety()
    kept, blocked = filter_candidates(
        ctx.conn,
        ctx.safety_llm,
        model=(safety.llm_provider, safety.model_name),
        candidates=state["candidates"],
        blocklist=ctx.blocklist,
    )
    for c in kept:  # only safe terms (with clean posts) are saved
        db.save_candidate(ctx.conn, c.term, c.reason, state["day"], c.posts)
    return {"kept": [c.term for c in kept], "blocked": blocked}


def investigate_node(state: DailyState, runtime: Runtime[Context]) -> dict:
    """New candidates (in the Scout's order) and too_early terms whose recheck day came."""
    ctx, day = runtime.context, state["day"]
    new = set(db.terms_with_status(ctx.conn, "candidate"))
    todo = db.due_rechecks(ctx.conn, day) + [t for t in state["kept"] if t in new]
    todo = list(dict.fromkeys(todo))[: ctx.settings.max_investigations_per_day]
    out = {}
    for term in todo:
        verdict = investigate(ctx.conn, term, day, ctx.investigator, ctx.x, ctx.bluesky,
                              ctx.lookups, ctx.lock, ctx.settings, ctx.blocklist,
                              ctx.investigator_checklist)  # fmt: skip
        out[term] = verdict.verdict if verdict else "no answer"
    return {"investigated": out}


def decode_node(state: DailyState, runtime: Runtime[Context]) -> dict:
    """Every rising term not yet published (today's, and any that failed before)."""
    ctx, day = runtime.context, state["day"]
    out = {}
    for term in db.terms_with_status(ctx.conn, "rising")[: ctx.settings.max_decodes_per_day]:
        d = decode(ctx.conn, term, day, ctx.decoder, ctx.x, ctx.bluesky, ctx.lookups, ctx.lock,
                   ctx.settings)  # fmt: skip
        if d is None:
            out[term] = "no meaning"
        elif d.safety != "safe":
            out[term] = f"blocked: {d.safety}"  # already removed from public tables
        else:
            out[term] = f"confidence {d.confidence:.2f}"
    return {"decoded": out}


def publish_node(state: DailyState, runtime: Runtime[Context]) -> dict:
    ctx = runtime.context
    decoded = [t for t, r in state["decoded"].items() if r.startswith("confidence")]
    return {
        "published": {t: publish_term(ctx.conn, t, state["day"], ctx.blocklist) for t in decoded}
    }


def build_graph() -> CompiledStateGraph:
    g = StateGraph(DailyState, context_schema=Context)
    g.add_node("collect", collect_node)
    g.add_node("scout", scout_node)
    g.add_node("safety", safety_node)
    g.add_node("investigate", investigate_node)
    g.add_node("decode", decode_node)
    g.add_node("publish", publish_node)
    g.add_edge(START, "collect")
    g.add_edge("collect", "scout")
    g.add_edge("scout", "safety")
    g.add_edge("safety", "investigate")
    g.add_edge("investigate", "decode")
    g.add_edge("decode", "publish")
    g.add_edge("publish", END)
    return g.compile()
