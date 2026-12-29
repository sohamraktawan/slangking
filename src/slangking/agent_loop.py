"""The agent loop both agents use (Investigator and Decoder), built by hand in LangGraph:

    START -> agent -> route?
                        |-- called the answer tool -------------------> finish -> END
                        |-- asked for tools, budget and rounds left --> tools -> agent (loop)
                        '-- anything else (no tools, budget gone) ----> force  -> END

- agent:  the LLM with the agent's tools AND its answer schema bound as one more tool
          (e.g. "RisingVerdict"). It answers by calling that tool, so the final answer
          costs no extra LLM call.
- route:  plain code. The LLM chooses *what* to look at; code enforces the *limits*.
- tools:  LangGraph's ToolNode runs the requested tools (in parallel threads) and adds
          their results to the conversation. Back to the agent only if budget is left.
- finish: reads the answer tool's arguments into the schema (validated by Pydantic).
- force:  the agent stopped without answering (or ran out of budget): one structured
          call over a text transcript of the conversation gets the answer anyway.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, ValidationError

from slangking import db
from slangking.llm import ask_structured
from slangking.prompts import FINAL_ANSWER_PROMPT


class LoopState(TypedDict, total=False):
    term: str
    # add_messages is a "reducer": when a node returns {"messages": [m]}, LangGraph
    # appends m to the list instead of replacing it. That's how the conversation grows.
    messages: Annotated[list[AnyMessage], add_messages]
    rounds: int  # how many times the agent node has run
    answer: Any  # the answer schema instance, or None; set by finish / force
    forced: str  # set by force only: its thinking summary ('' if none), for the trace


@dataclass
class Models:
    agent: BaseChatModel  # picks tools (default effort: real decisions)
    conclude: BaseChatModel  # the forced final answer (low effort)
    provider: str
    name: str


def tool_error(e: Exception) -> str:
    """A tool that fails (a network error, a refused call) answers the agent with this text
    instead of crashing the run. The agent must not read it as "zero"."""
    return (
        f"Tool failed: {type(e).__name__}: {e}. This data is missing, not zero: "
        "don't count it as evidence either way."
    )


def build_agent_loop(
    conn,
    models: Models,
    tools: list,
    answer_schema: type[BaseModel],
    has_budget: Callable[[], bool],
    max_rounds: int,
    system_prompt: str,
    purpose: str,  # e.g. "investigator", for the llm_calls log
) -> CompiledStateGraph:
    answer_name = answer_schema.__name__
    agent_llm = models.agent.bind_tools([*tools, answer_schema])  # tells the LLM what exists

    def agent(state: LoopState) -> dict:
        start = datetime.now(UTC)
        reply = agent_llm.invoke([SystemMessage(system_prompt), *state["messages"]])
        latency = round((datetime.now(UTC) - start).total_seconds() * 1000)
        log_call(conn, models, purpose, reply.usage_metadata, latency)
        return {"messages": [reply], "rounds": state["rounds"] + 1}

    def route(state: LoopState) -> str:
        calls = state["messages"][-1].tool_calls
        if any(c["name"] == answer_name for c in calls):
            return "finish"
        if calls and has_budget() and state["rounds"] < max_rounds:
            return "tools"
        return "force"

    def finish(state: LoopState) -> dict:
        call = next(c for c in state["messages"][-1].tool_calls if c["name"] == answer_name)
        try:
            return {"answer": answer_schema.model_validate(call["args"])}
        except ValidationError:
            return force(state)  # malformed answer: ask once more, structured

    def force(state: LoopState) -> dict:
        # The conversation goes in as plain text: a request containing tool calls must also
        # define the tools, which a structured-output call can't do.
        prompt = transcript(state["messages"]) + "\n\n" + FINAL_ANSWER_PROMPT
        reply = ask_structured(models.conclude, answer_schema, system_prompt, prompt)
        log_call(conn, models, f"{purpose}_final", reply.usage, reply.latency_ms)
        return {"answer": reply.parsed, "forced": thinking_text(reply.raw)}

    g = StateGraph(LoopState)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(tools, handle_tool_errors=tool_error))
    g.add_node("finish", finish)
    g.add_node("force", force)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", route, ["tools", "finish", "force"])
    # Budget gone after the tools ran: answer now (an extra agent turn couldn't use tools).
    g.add_conditional_edges(
        "tools", lambda state: "agent" if has_budget() else "force", ["agent", "force"]
    )
    g.add_edge("finish", END)
    g.add_edge("force", END)
    return g.compile()


def run_loop(
    graph: CompiledStateGraph,
    term: str,
    first_message: str,
    on_step: Callable[[str, dict], None] | None = None,
) -> dict:
    """Run a compiled loop and return its final values (answer, rounds, messages).

    stream(stream_mode="updates") yields {node_name: what_it_returned} after each step,
    so callers can show progress live.
    """
    start = {"term": term, "messages": [HumanMessage(first_message)], "rounds": 0}
    final: dict = {"rounds": 0, "answer": None, "messages": list(start["messages"])}
    for step in graph.stream(start, stream_mode="updates"):
        for node, update in step.items():
            final["messages"] += update.get("messages", [])
            final.update({k: v for k, v in update.items() if k != "messages"})
            if on_step:
                on_step(node, update)
    return final


def transcript(messages: list[BaseMessage]) -> str:
    """The conversation as plain text: requests, tool calls and their results."""
    lines = []
    for m in messages:
        if m.type == "human":
            lines.append(f"Request: {m.text}")
        elif m.type == "ai":
            if m.text:
                lines.append(f"Agent: {m.text}")
            lines += [f"Agent calls {c['name']}({c['args']})" for c in m.tool_calls]
        elif m.type == "tool":
            lines.append(f"Result: {m.text}")
    return "\n".join(lines)


def thinking_text(message: BaseMessage | None) -> str:
    """The thinking summary in a Claude message ('' if none: other providers, or none sent).
    LangChain keeps it as {"type": "thinking", "thinking": "..."} blocks in .content."""
    if message is None or not isinstance(message.content, list):
        return ""
    return "\n".join(
        b.get("thinking", "")
        for b in message.content
        if isinstance(b, dict) and b.get("type") == "thinking" and b.get("thinking")
    )


def trace_steps(system_prompt: str, final: dict, answer_name: str) -> list[dict]:
    """A finished loop as trace rows, in order: the system prompt, the first message, then per
    agent turn its thinking, text and tool calls, each FULL tool result, and the answer
    (or the forced answer, when the agent didn't give one itself)."""
    steps = [{"kind": "system", "content": system_prompt}]
    for m in final["messages"]:
        if m.type == "human":
            steps.append({"kind": "prompt", "content": m.text})
        elif m.type == "ai":
            if thinking := thinking_text(m):
                steps.append({"kind": "thinking", "content": thinking})
            if m.text:
                steps.append({"kind": "text", "content": m.text})
            for c in m.tool_calls:
                kind = "answer" if c["name"] == answer_name else "tool_call"
                steps.append({"kind": kind, "content": {"tool": c["name"], "args": c["args"]}})
        elif m.type == "tool":
            steps.append({"kind": "tool_result", "content": {"tool": m.name, "result": m.text}})
    if "forced" in final:
        answer = final["answer"].model_dump() if final["answer"] is not None else None
        steps.append({"kind": "forced", "content": {"thinking": final["forced"], "answer": answer}})
    return steps


def save_trace(conn, agent: str, term: str, day, system_prompt: str, final: dict,
               answer_name: str) -> None:  # fmt: skip
    steps = trace_steps(system_prompt, final, answer_name)
    db.save_trace(conn, agent, f"{agent}:{day.isoformat()}:{term}", term, day, steps)


def tool_call_log(messages: list[BaseMessage]) -> list[dict]:
    """Every tool call in a finished conversation with (the start of) its result."""
    results = {m.tool_call_id: m.text for m in messages if m.type == "tool"}
    return [
        {"tool": c["name"], "args": c["args"], "result": results.get(c["id"], "")[:500]}
        for m in messages
        if m.type == "ai"
        for c in m.tool_calls
    ]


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
