"""The agent loop both agents use (Investigator and Skeptic), built by hand in LangGraph:

    START -> agent -> should_continue? --yes--> tools -> agent (loop)
                            |
                            no
                            v
                         conclude -> END

- agent:    the LLM with tools bound. Answers with tool calls, or a note when it's done.
- should_continue: plain code. Loops only if the LLM asked for tools AND budget and
            rounds remain. The LLM chooses *what* to look at; code enforces the *limits*.
- tools:    LangGraph's ToolNode runs the requested tools and adds their results.
- conclude: agent-specific; turns what was gathered into a structured result.

The two agents differ only in prompt, tools and conclude step.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode

from slangking import db
from slangking.investigator_tools import Evidence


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
    evidence: Evidence,
    max_rounds: int,
    system_prompt: str,
    purpose: str,  # e.g. "investigator", for the llm_calls log
    conclude: Callable[[LoopState], dict],
) -> CompiledStateGraph:
    agent_llm = models.agent.bind_tools(tools)  # tells the LLM which tools exist

    def agent(state: LoopState) -> dict:
        start = datetime.now(UTC)
        reply = agent_llm.invoke([SystemMessage(system_prompt), *state["messages"]])
        latency = round((datetime.now(UTC) - start).total_seconds() * 1000)
        log_call(conn, models, purpose, reply.usage_metadata, latency)
        return {"messages": [reply], "rounds": state["rounds"] + 1}

    def should_continue(state: LoopState) -> str:
        wants_tools = bool(state["messages"][-1].tool_calls)
        if wants_tools and evidence.posts_left > 0 and state["rounds"] < max_rounds:
            return "tools"
        return "conclude"

    g = StateGraph(LoopState)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(tools))
    g.add_node("conclude", conclude)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", should_continue, ["tools", "conclude"])
    g.add_edge("tools", "agent")
    g.add_edge("conclude", END)
    return g.compile()


def run_loop(
    graph: CompiledStateGraph,
    term: str,
    first_message: str,
    on_step: Callable[[str, dict], None] | None = None,
) -> dict:
    """Run a compiled loop and return its final values (result, rounds, messages).

    stream(stream_mode="updates") yields {node_name: what_it_returned} after each step,
    so callers can show progress live.
    """
    start = {"term": term, "messages": [HumanMessage(first_message)], "rounds": 0}
    final: dict = {"rounds": 0, "result": {}}
    for step in graph.stream(start, stream_mode="updates"):
        for node, update in step.items():
            final.update({k: v for k, v in update.items() if k != "messages"})
            if on_step:
                on_step(node, update)
    return final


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
