"""Investigator: the first real agent. It decides which evidence to gather about a term,
reads it, and decides when it has enough. Built by hand as a small LangGraph graph:

    START -> agent -> should_continue? --yes--> tools -> agent (loop)
                            |
                            no
                            v
                         conclude -> END

- agent:    the LLM with tools bound. Answers with tool calls, or a note when it's done.
- should_continue: plain code. Loops only if the LLM asked for tools AND budget and
            rounds remain. The LLM chooses *what* to read; code enforces the *limits*.
- tools:    LangGraph's ToolNode runs the requested tools and adds their results.
- conclude: one structured LLM call turns the posts read into an Investigation.
"""

import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode

from slangking import db
from slangking.budget import BudgetGuard
from slangking.investigator_tools import Evidence, make_tools
from slangking.llm import ask_structured
from slangking.prompts import CONCLUDE_PROMPT, INVESTIGATOR_PROMPT
from slangking.schemas import Investigation


class InvestigatorState(TypedDict, total=False):
    term: str
    # add_messages is a "reducer": when a node returns {"messages": [m]}, LangGraph
    # appends m to the list instead of replacing it. That's how the conversation grows.
    messages: Annotated[list[AnyMessage], add_messages]
    rounds: int  # how many times the agent node has run
    investigation: Investigation | None  # set by conclude
    example_keys: list[str]  # "platform:id" of the chosen examples, set by conclude


@dataclass
class Models:
    agent: BaseChatModel  # picks tools (default effort: real decisions)
    conclude: BaseChatModel  # writes the final structured answer (low effort)
    provider: str
    name: str


def build_investigator(
    conn: sqlite3.Connection,
    models: Models,
    tools: list,
    evidence: Evidence,
    max_rounds: int,
) -> CompiledStateGraph:
    agent_llm = models.agent.bind_tools(tools)  # tells the LLM which tools exist

    def agent(state: InvestigatorState) -> dict:
        start = datetime.now(UTC)
        reply = agent_llm.invoke([SystemMessage(INVESTIGATOR_PROMPT), *state["messages"]])
        _log(conn, models, "investigator", reply.usage_metadata, start)
        return {"messages": [reply], "rounds": state["rounds"] + 1}

    def should_continue(state: InvestigatorState) -> str:
        wants_tools = bool(state["messages"][-1].tool_calls)
        if wants_tools and evidence.posts_left > 0 and state["rounds"] < max_rounds:
            return "tools"
        return "conclude"

    def conclude(state: InvestigatorState) -> dict:
        keys = list(evidence.seen)
        if not keys:  # nothing read: don't let the LLM guess a meaning
            return {"investigation": None, "example_keys": []}
        posts = "\n".join(
            f"[{i}] @{evidence.seen[k]['author_handle']}: {evidence.seen[k]['text']}"
            for i, k in enumerate(keys, 1)
        )
        notes = state["messages"][-1].text or "(none)"
        prompt = f'Term: "{state["term"]}"\n\nInvestigator notes: {notes}\n\nPosts:\n{posts}'
        reply = ask_structured(models.conclude, Investigation, CONCLUDE_PROMPT, prompt)
        db.log_llm_call(
            conn,
            provider=models.provider,
            model=models.name,
            purpose="conclude",
            latency_ms=reply.latency_ms,
            created_at=datetime.now(UTC).isoformat(),
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
        )
        inv = reply.parsed
        if inv is None:
            return {"investigation": None, "example_keys": []}
        # Examples are picked by number, so they can only be posts the agent really read.
        examples = [keys[n - 1] for n in inv.example_numbers if 1 <= n <= len(keys)]
        return {"investigation": inv, "example_keys": examples}

    g = StateGraph(InvestigatorState)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(tools))
    g.add_node("conclude", conclude)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", should_continue, ["tools", "conclude"])
    g.add_edge("tools", "agent")
    g.add_edge("conclude", END)
    return g.compile()


def investigate(
    conn: sqlite3.Connection,
    term: str,
    day: date,
    models: Models,
    bluesky: BudgetGuard,
    blocklist: re.Pattern,
    posts_budget: int,
    max_rounds: int,
    on_step: Callable[[str, dict], None] | None = None,
) -> Investigation | None:
    """Run the Investigator on one term and save the result. Returns None if it found nothing."""
    evidence = Evidence(posts_left=posts_budget)
    graph = build_investigator(
        conn, models, make_tools(conn, bluesky, evidence, day), evidence, max_rounds
    )
    start = {
        "term": term,
        "messages": [
            HumanMessage(
                f'Investigate the term "{term}". Today is {day}. Post budget: {posts_budget} '
                f"posts; at most {max_rounds} tool rounds."
            )
        ],
        "rounds": 0,
    }

    # stream(stream_mode="updates") yields {node_name: what_it_returned} after each step,
    # so we can show the agent's progress live and keep the final values.
    final: dict = {"rounds": 0}
    for step in graph.stream(start, stream_mode="updates"):
        for node, update in step.items():
            final.update(update)
            if on_step:
                on_step(node, update)

    inv = final.get("investigation")
    if inv is None:
        return None
    # Examples will be shown publicly later: they must pass the word list.
    examples = [evidence.seen[k] for k in final["example_keys"]]
    examples = [p for p in examples if not blocklist.search(p["text"])]
    db.save_investigation(
        conn,
        term=term,
        day=day,
        meaning=inv.meaning,
        usage=inv.usage,
        confidence=inv.confidence,
        evidence_note=inv.evidence_note,
        example_keys=[f"{p['platform']}:{p['id']}" for p in examples],
        posts_read=posts_budget - evidence.posts_left,
        tool_rounds=final["rounds"],
        model=models.name,
        created_at=datetime.now(UTC).isoformat(),
    )
    db.link_posts(conn, term, examples)
    return inv


def _log(conn, models: Models, purpose: str, usage: dict | None, start: datetime) -> None:
    usage = usage or {}
    db.log_llm_call(
        conn,
        provider=models.provider,
        model=models.name,
        purpose=purpose,
        latency_ms=round((datetime.now(UTC) - start).total_seconds() * 1000),
        created_at=datetime.now(UTC).isoformat(),
        input_tokens=usage.get("input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
    )
