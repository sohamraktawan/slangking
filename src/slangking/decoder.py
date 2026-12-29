"""Decoder: works out what a rising slang term means, with a confidence.

It runs the shared agent loop (agent_loop.py) with its own tools (decoder_tools.py): posts
on X and Bluesky, replies, the authors' accounts (bios: who uses it, in what context) and
the web. Code then checks its answer: each example sentence (written by the Decoder, so no
real post is published) must be based on a post it really read, use the term and not copy
that post; sources must be URLs a tool really returned; no author handle may reach the
public text.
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
from slangking.schemas import Decoding, Example
from slangking.scout import contains

NOTHING = re.compile(r"(?!)")  # a pattern that never matches
MAX_SHARED_WORDS = 5  # an example may share at most 5 words in a row with its post (not a copy)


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

    # Code checks: examples written from posts it read (and not copied), sources only from
    # real search results, and no handles in anything that will be public.
    scrub = lambda text: _no_handles(text, evidence.handles)  # noqa: E731 (word list: publish)
    kept = [e for e in answer.examples if example_ok(e, term, evidence.seen)]
    examples = [e.model_copy(update={"text": scrub(e.text)}) for e in kept]
    based_on = list(dict.fromkeys(e.based_on for e in examples))  # the source posts, once each
    # Saved by full id ("bluesky:at://..."): agents see short keys, the database needs the id.
    source_ids = [f"{evidence.seen[k]['platform']}:{evidence.seen[k]['id']}" for k in based_on]
    answer = answer.model_copy(
        update={
            "meaning": scrub(answer.meaning),
            "usage": scrub(answer.usage),
            "who_uses_it": scrub(answer.who_uses_it),
            "other_senses": [scrub(s) for s in answer.other_senses],
            "evidence_note": scrub(answer.evidence_note),
            "examples": examples,
            "sources": [u for u in answer.sources if u in evidence.web_urls],
        }
    )
    # The source posts are internal provenance (never published; purge-raw deletes them).
    # Fetched live, they aren't in our database yet: store them, then link them.
    new = [evidence.fetched[k] for k in based_on if k in evidence.fetched]
    db.save_posts(conn, new, day, COMMUNITY, f"term:{term}")
    db.link_posts(conn, term, [evidence.seen[k] for k in based_on])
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
        examples=[e.text for e in examples],
        example_posts=source_ids,
        sources=answer.sources,
        posts_read=len(evidence.seen),
        tool_rounds=final["rounds"],
        model=models.name,
        created_at=datetime.now(UTC).isoformat(),
    )
    return answer


def example_ok(example: Example, term: str, seen: dict[str, dict]) -> bool:
    """Keep an example only if code can confirm it: based on a post the agent really read,
    uses the term, and doesn't copy that post (so the post's author can't be found by
    searching the published sentence)."""
    post = seen.get(example.based_on)
    if post is None or not contains(example.text, term):
        return False
    return longest_shared_run(example.text, post["text"]) <= MAX_SHARED_WORDS


def longest_shared_run(a: str, b: str) -> int:
    """The most words in a row that two texts share (lowercase, punctuation ignored)."""
    wa, wb = re.findall(r"\w+", a.lower()), re.findall(r"\w+", b.lower())
    best = 0
    prev = [0] * (len(wb) + 1)  # prev[j]: run length ending at the previous word of a and wb[j-1]
    for x in wa:
        cur = [0] * (len(wb) + 1)
        for j, y in enumerate(wb, 1):
            if x == y:
                cur[j] = prev[j - 1] + 1
                best = max(best, cur[j])
        prev = cur
    return best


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
