"""The agent loop both agents use (Investigator and Skeptic), built by hand in LangGraph:

    START -> agent -> should_continue? --yes--> tools -> budget left? --yes--> agent (loop)
                            |                                 |
                            no                                no
                            v                                 v
                         conclude -> END  <-------------------+

- agent:    the LLM with tools bound. Answers with tool calls, or a note when it's done.
- should_continue: plain code. Loops only if the LLM asked for tools AND budget and
            rounds remain. The LLM chooses *what* to look at; code enforces the *limits*.
            Each agent brings its own budget check (has_budget).
- tools:    LangGraph's ToolNode runs the requested tools and adds their results.
- conclude: agent-specific; turns what was gathered into a structured result.

The two agents (Investigator, Verifier) differ only in prompt, tools, budget and
conclude step.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage, BaseMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode

from slangking import db


class LoopState(TypedDict, total=False):
    term: str
    # add_messages is a "reducer": when a node returns {"messages": [m]}, LangGraph
    # appends m to the list instead of replacing it. That's how the conversation grows.
    messages: Annotated[list[AnyMessage], add_messages]
    rounds: int  # how many times the agent node has run
    result: dict[str, Any]  # set by conclude


@dataclass
class Models:
    agent: BaseChatModel  # picks tools (default effort: real decisions)
    conclude: BaseChatModel  # writes the final structured answer (low effort)
    provider: str
    name: str


def build_agent_loop(
    conn,
    models: Models,
    tools: list,
    has_budget: Callable[[], bool],
    max_rounds: int,
    system_prompt: str,
    purpose: str,  # e.g. "investigator", for the llm_calls log
    conclude: Callable[[LoopState], dict],
    on_usage: Callable[[dict], None] | None = None,  # e.g. the Verifier's cost budget
) -> CompiledStateGraph:
    agent_llm = models.agent.bind_tools(tools)  # tells the LLM which tools exist

    def agent(state: LoopState) -> dict:
        start = datetime.now(UTC)
        reply = agent_llm.invoke([SystemMessage(system_prompt), *state["messages"]])
        latency = round((datetime.now(UTC) - start).total_seconds() * 1000)
        log_call(conn, models, purpose, reply.usage_metadata, latency)
        if on_usage:
            on_usage(reply.usage_metadata or {})
        return {"messages": [reply], "rounds": state["rounds"] + 1}

    def should_continue(state: LoopState) -> str:
        wants_tools = bool(state["messages"][-1].tool_calls)
        if wants_tools and has_budget() and state["rounds"] < max_rounds:
            return "tools"
        return "conclude"

    g = StateGraph(LoopState)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(tools))
    g.add_node("conclude", conclude)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", should_continue, ["tools", "conclude"])
    # Budget gone after the tools ran: skip the extra LLM turn, it couldn't call anything.
    g.add_conditional_edges(
        "tools", lambda state: "agent" if has_budget() else "conclude", ["agent", "conclude"]
    )
    g.add_edge("conclude", END)
    return g.compile()


def run_loop(
    graph: CompiledStateGraph,
    term: str,
    messages: list[BaseMessage],
    on_step: Callable[[str, dict], None] | None = None,
) -> dict:
    """Run a compiled loop from `messages` and return its final values.

    `messages` can be a fresh conversation (one HumanMessage) or an earlier one plus a new
    request (the Investigator's re-check). The returned "messages" is the whole
    conversation, so it can be continued later.

    stream(stream_mode="updates") yields {node_name: what_it_returned} after each step,
    so callers can show progress live.
    """
    start = {"term": term, "messages": list(messages), "rounds": 0}
    final: dict = {"rounds": 0, "result": {}, "messages": list(start["messages"])}
    for step in graph.stream(start, stream_mode="updates"):
        for node, update in step.items():
            final["messages"] += update.get("messages", [])
            final.update({k: v for k, v in update.items() if k != "messages"})
            if on_step:
                on_step(node, update)
    return final


def close_open_tool_calls(messages: list[BaseMessage]) -> list[BaseMessage]:
    """If a conversation stopped right after the LLM asked for tools (budget ran out), the
    API requires an answer to each call before anything else: say they weren't run.
    Call this on an old conversation BEFORE appending a new message to it."""
    messages = list(messages)
    last_ai = next((m for m in reversed(messages) if m.type == "ai"), None)
    answered = {m.tool_call_id for m in messages if m.type == "tool"}
    for call in getattr(last_ai, "tool_calls", None) or []:
        if call["id"] not in answered:
            messages.append(ToolMessage("Not run: budget exhausted.", tool_call_id=call["id"]))
    return messages


def log_call(conn, models: Models, purpose: str, usage: dict | None, latency_ms: int) -> None:
    usage = usage or {}
    db.log_llm_call(
        conn,
        provider=models.provider,
        model=models.name,
        purpose=purpose,
        latency_ms=latency_ms,
        created_at=datetime.now(UTC).isoformat(),
        input_tokens=usage.get("input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
    )
