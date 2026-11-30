"""The main daily graph (LangGraph).

    START -> collect -> scout -> safety -> END

How LangGraph works here:
- State (DailyState): a dict that flows through the graph. Each node receives the
  current state and returns only the keys it wants to change; LangGraph merges them in.
- Context: things every node needs but that aren't "data of this run" (DB connection,
  LLMs, sources). Passed once at invoke(..., context=...) and read via runtime.context.
  Tests pass fakes here.
- Nodes are plain functions. Being in a graph doesn't make something an agent; the
  Investigator in Stage 3 will be a subgraph with a loop. That's an agent.
"""

import re
import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import TypedDict

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime

from slangking import db
from slangking.budget import BudgetGuard
from slangking.collector import CommunityResult, collect
from slangking.communities import Community
from slangking.config import Settings
from slangking.safety import filter_candidates
from slangking.scout import Candidate, run_scout


class DailyState(TypedDict, total=False):
    day: date  # input
    collected: list[CommunityResult]  # set by collect
    candidates: list[Candidate]  # set by scout
    kept: list[str]  # set by safety
    blocked: list[str]  # set by safety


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
        skip=db.blocked_terms(ctx.conn),  # never re-propose a blocked term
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
    for c in kept:  # only safe terms (with clean example posts) are saved
        db.save_candidate(ctx.conn, c.term, c.why, state["day"], c.posts)
    return {"kept": [c.term for c in kept], "blocked": blocked}


def build_graph() -> CompiledStateGraph:
    g = StateGraph(DailyState, context_schema=Context)
    g.add_node("collect", collect_node)
    g.add_node("scout", scout_node)
    g.add_node("safety", safety_node)
    g.add_edge(START, "collect")
    g.add_edge("collect", "scout")
    g.add_edge("scout", "safety")
    g.add_edge("safety", END)
    return g.compile()
