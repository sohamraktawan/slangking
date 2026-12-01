"""Investigator: works out what a candidate term means.

It runs the shared agent loop (agent_loop.py) with its own tools (investigator_tools.py)
and a conclude step that turns the posts it read into an Investigation. The Verifier can
send it back once with a targeted re-check request (see pipeline.py): it then continues
its own previous conversation, with the posts it already read still counted.
"""

import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime

from langchain_core.messages import BaseMessage, HumanMessage

from slangking import db
from slangking.agent_loop import (
    LoopState,
    Models,
    build_agent_loop,
    close_open_tool_calls,
    log_call,
    run_loop,
)
from slangking.budget import BudgetGuard
from slangking.investigator_tools import Evidence, make_tools
from slangking.llm import ask_structured
from slangking.prompts import CONCLUDE_PROMPT, INVESTIGATOR_PROMPT
from slangking.schemas import Investigation

__all__ = ["Investigated", "Models", "investigate"]


@dataclass
class Investigated:
    investigation: Investigation
    examples: list[dict]  # the example posts (passed the word list)
    evidence: Evidence  # every post it read (their ids go to the Verifier)
    messages: list[BaseMessage]  # its whole conversation, kept for a re-check

    @property
    def evidence_ids(self) -> list[str]:
        return list(self.evidence.seen)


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
    recheck_of: Investigated | None = None,  # set = a re-check the Verifier asked for
    recheck_request: str = "",
) -> Investigated | None:
    """Run the Investigator on one term and save the result. None if it found nothing."""
    if recheck_of:  # same evidence tracker (already-read posts stay counted), fresh budget
        evidence = recheck_of.evidence
        evidence.posts_left = posts_budget
        messages = close_open_tool_calls(recheck_of.messages) + [
            HumanMessage(
                f"A verifier asks for one targeted re-check: {recheck_request}\n"
                f"Post budget: {posts_budget} posts; at most {max_rounds} tool rounds."
            )
        ]
    else:
        evidence = Evidence(posts_left=posts_budget)
        messages = [HumanMessage(_first_message(term, day, posts_budget, max_rounds))]

    def conclude(state: LoopState) -> dict:
        keys = list(evidence.seen)
        if not keys:  # nothing read: don't let the LLM guess a meaning
            return {"result": {}}
        posts = "\n".join(
            f"[{i}] @{evidence.seen[k]['author_handle']}: {evidence.seen[k]['text']}"
            for i, k in enumerate(keys, 1)
        )
        last_ai = next((m for m in reversed(state["messages"]) if m.type == "ai"), None)
        notes = (last_ai.text if last_ai else "") or "(none)"
        prompt = f'Term: "{term}"\n\nInvestigator notes: {notes}\n\nPosts:\n{posts}'
        reply = ask_structured(models.conclude, Investigation, CONCLUDE_PROMPT, prompt)
        log_call(conn, models, "conclude", reply.usage, reply.latency_ms)
        if reply.parsed is None:
            return {"result": {}}
        # Examples are picked by number, so they can only be posts the agent really read.
        numbers = reply.parsed.example_numbers
        example_keys = [keys[n - 1] for n in numbers if 1 <= n <= len(keys)]
        return {"result": {"investigation": reply.parsed, "example_keys": example_keys}}

    graph = build_agent_loop(
        conn,
        models,
        make_tools(conn, bluesky, evidence, day),
        lambda: evidence.posts_left > 0,
        max_rounds,
        INVESTIGATOR_PROMPT,
        "investigator",
        conclude,
    )
    final = run_loop(graph, term, messages, on_step)

    inv = final["result"].get("investigation")
    if inv is None:
        return None
    # Examples will be shown publicly: they must pass the word list.
    examples = [evidence.seen[k] for k in final["result"]["example_keys"]]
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
        evidence_keys=list(evidence.seen),
        posts_read=len(evidence.seen),
        tool_rounds=final["rounds"],
        model=models.name,
        created_at=datetime.now(UTC).isoformat(),
    )
    db.link_posts(conn, term, examples)
    return Investigated(inv, examples, evidence, final["messages"])


def _first_message(term: str, day: date, posts_budget: int, max_rounds: int) -> str:
    return (
        f'Investigate the term "{term}". Today is {day}. Post budget: {posts_budget} posts; '
        f"at most {max_rounds} tool rounds."
    )
