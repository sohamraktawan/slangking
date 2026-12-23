"""Decoder: works out what a rising slang term means, with a confidence.

It runs the shared agent loop (agent_loop.py) with its own tools (decoder_tools.py): posts
on X and Bluesky, replies, the authors' accounts (bios: who uses it, in what context) and
the web. Code then checks its answer: examples must be posts it really read, sources must
be URLs a tool really returned, and no author handle may reach the public text.
"""

import re
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, date, datetime

from slangking import bluesky_tools, db
from slangking.agent_loop import Models, build_agent_loop, run_loop, save_trace, tool_call_log
from slangking.budget import BudgetGuard
from slangking.config import Settings
from slangking.decoder_tools import COMMUNITY, Evidence, make_tools
from slangking.lookups import Lookups
from slangking.prompts import DECODER_PROMPT
from slangking.safety import public_text
from slangking.schemas import Decoding

NOTHING = re.compile(r"(?!)")  # a pattern that never matches


def decode(
    conn: sqlite3.Connection,
    term: str,
    day: date,
    models: Models,
    x: BudgetGuard,
    bluesky: BudgetGuard,
    lookups: Lookups,
    lock: threading.Lock,  # the same lock `lookups` uses
    settings: Settings,
    on_step: Callable[[str, dict], None] | None = None,
) -> Decoding | None:
    """Decode one term and save the result. None = no meaning found (try again later)."""
    evidence = Evidence(posts_left=settings.decoder_posts_per_term, term=term)
    if settings.bluesky_source == "live":  # real Bluesky: its own tools
        tools = bluesky_tools.decoder_tools(conn, bluesky, lookups, evidence, day, lock)
    else:
        tools = make_tools(conn, x, bluesky, lookups, evidence, day, lock)
    graph = build_agent_loop(
        conn,
        models,
        tools,
        Decoding,
        lambda: evidence.posts_left > 0,
        settings.decoder_max_rounds,
        DECODER_PROMPT,
        "decoder",
    )
    final = run_loop(graph, term, first_message(conn, term, day, settings), on_step)
    db.save_tool_calls(conn, "decoder", term, day, tool_call_log(final["messages"]))
    save_trace(conn, "decoder", term, day, DECODER_PROMPT, final, "Decoding")

    answer: Decoding | None = final["answer"]
    if answer is None or not evidence.seen or not answer.meaning.strip():
        return None  # nothing read, or no meaning: don't let the LLM guess

    # Safety, now that the meaning is known (the safety filter only saw the term and 2 posts):
    # an unsafe term is logged in safety_checks and removed from every public table.
    if answer.safety != "safe":
        category = "other" if answer.safety == "other_unsafe" else answer.safety
        db.log_safety_check(conn, term, True, category,
                            answer.safety_reason or "the Decoder judged the meaning unsafe",
                            f"decoder:{models.name}", datetime.now(UTC).isoformat())  # fmt: skip
        db.remove_term(conn, term)
        return answer

    # Code checks: examples only from posts it read, sources only from real search results,
    # and no handles in anything that will be public.
    examples = [k for k in answer.example_ids if k in evidence.seen]
    # Saved by full id ("bluesky:at://..."): agents see short keys, the database needs the id.
    example_ids = [f"{evidence.seen[k]['platform']}:{evidence.seen[k]['id']}" for k in examples]
    scrub = lambda text: _no_handles(text, evidence.handles)  # noqa: E731 (word list: publish)
    answer = answer.model_copy(
        update={
            "meaning": scrub(answer.meaning),
            "usage": scrub(answer.usage),
            "who_uses_it": scrub(answer.who_uses_it),
            "other_senses": [scrub(s) for s in answer.other_senses],
            "evidence_note": scrub(answer.evidence_note),
            "example_ids": examples,
            "sources": [u for u in answer.sources if u in evidence.web_urls],
        }
    )
    # Example posts fetched live aren't in our database yet: store them, then link them.
    new = [evidence.fetched[k] for k in examples if k in evidence.fetched]
    db.save_posts(conn, new, day, COMMUNITY, f"term:{term}")
    db.link_posts(conn, term, [evidence.seen[k] for k in examples])
    db.save_decoding(
        conn,
        term=term,
        day=day,
        meaning=answer.meaning,
        usage=answer.usage,
        who_uses_it=answer.who_uses_it,
        other_senses=answer.other_senses,
        confidence=answer.confidence,
        evidence_note=answer.evidence_note,
        example_posts=example_ids,
        sources=answer.sources,
        posts_read=len(evidence.seen),
        tool_rounds=final["rounds"],
        model=models.name,
        created_at=datetime.now(UTC).isoformat(),
    )
    return answer


def first_message(conn: sqlite3.Connection, term: str, day: date, s: Settings) -> str:
    lines = [f'Work out what "{term}" means. Today is {day}.']
    inv = db.latest_investigation(conn, term)
    if inv:
        lines.append(f"The investigator found it is rising slang: {inv['reason']}")
    lines.append(f"Budget: {s.decoder_posts_per_term} posts; at most {s.decoder_max_rounds} turns.")
    return "\n".join(lines)


def _no_handles(text: str, handles: set[str]) -> str:
    """Public text names no one. (The word list check happens when publishing: a hit there
    blocks the whole term, not just the text.)"""
    return public_text(text, handles, NOTHING)
