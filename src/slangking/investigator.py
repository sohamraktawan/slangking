"""Investigator: decides whether a candidate term is RISING SLANG.

It runs the shared agent loop (agent_loop.py) with its own tools (investigator_tools.py):
the term's history on X and Bluesky (posts per day, accounts, questions), replies, the web,
search interest and reference lookups. Its checklist (config/checklists/) guides which tools
it calls; its answer has one field per checklist item. Code measures; the agent decides:
rising, too_early (look again in N days, its choice) or not_rising (what it is instead).
"""

import re
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel

from slangking import bluesky_tools, db, lifecycle
from slangking.agent_loop import Models, build_agent_loop, run_loop, save_trace, tool_call_log
from slangking.budget import BudgetGuard
from slangking.checklists import Checklist, answer_model, fields_of, render
from slangking.config import Settings
from slangking.investigator_tools import Probe, make_tools
from slangking.lookups import Lookups
from slangking.prompts import INVESTIGATOR_PROMPT
from slangking.safety import public_text
from slangking.schemas import RisingVerdict


def verdict_model(checklist: Checklist) -> type[BaseModel]:
    """The answer tool, generated from the checklist: items, `other`, then RisingVerdict's
    fields. Named RisingVerdict, the tool name the prompt asks for."""
    return answer_model(checklist, "RisingVerdict", RisingVerdict.__doc__ or "",
                        tail=fields_of(RisingVerdict))  # fmt: skip


def investigate(
    conn: sqlite3.Connection,
    term: str,
    day: date,
    models: Models,
    x: BudgetGuard,
    bluesky: BudgetGuard,
    lookups: Lookups,
    lock: threading.Lock,  # the same lock `lookups` uses
    settings: Settings,
    blocklist: re.Pattern,
    checklist: Checklist,
    on_step: Callable[[str, dict], None] | None = None,
) -> BaseModel | None:
    """Investigate one term, save the verdict and its checklist, and set the term's status.
    None = no answer."""
    probe = Probe(posts_left=settings.investigator_posts_per_term, term=term)
    if settings.bluesky_source == "live":  # real Bluesky: its own tools
        tools = bluesky_tools.investigator_tools(
            conn, bluesky, lookups, day, probe, settings.history_max_days, lock
        )
    else:
        tools = make_tools(conn, x, bluesky, lookups, day, probe, settings.history_max_days, lock)
    system_prompt = INVESTIGATOR_PROMPT + "\n\n" + render(checklist)
    graph = build_agent_loop(
        conn,
        models,
        tools,
        verdict_model(checklist),
        lambda: probe.posts_left > 0,
        settings.investigator_max_rounds,
        system_prompt,
        "investigator",
    )
    final = run_loop(graph, term, first_message(conn, term, day, settings), on_step)
    db.save_tool_calls(conn, "investigator", term, day, tool_call_log(final["messages"]))
    save_trace(conn, "investigator", term, day, system_prompt, final, "RisingVerdict")

    verdict = final["answer"]
    if verdict is None:
        return None  # status stays as it was; it can be tried again another day
    # The reason is shown on the website (judged terms): no handles, nothing from the word list.
    # The checklist evidence is not public, but gets the same cleaning (it lands in logs).
    handles = {p.author_handle.removesuffix(".bsky.social") for p in probe.seen.values()}
    verdict.reason = public_text(verdict.reason, handles, blocklist)
    verdict.other = public_text(verdict.other, handles, blocklist)
    for item in checklist.items:
        field = f"{item.name}_evidence"
        setattr(verdict, field, public_text(getattr(verdict, field), handles, blocklist))
    recheck = None
    if verdict.verdict == "too_early":  # the agent chose when; tomorrow if it didn't say
        recheck = day + timedelta(days=max(1, verdict.recheck_in_days))
    db.save_investigation(
        conn,
        term=term,
        day=day,
        verdict=verdict.verdict,
        kind=verdict.kind,
        reason=verdict.reason,
        confidence=verdict.confidence,
        recheck_on=recheck,
        signals=probe.signals,
        tool_rounds=final["rounds"],
        model=models.name,
        created_at=datetime.now(UTC).isoformat(),
    )
    db.save_checklist_run(conn, "investigator", term, day, checklist, probe.signals,
                          verdict.model_dump(), models.name)  # fmt: skip
    db.set_status(conn, term, verdict.verdict, verdict.reason, day, recheck)  # status = verdict
    if verdict.verdict == "rising":  # the Lifecycle Manager follows it from now on
        lifecycle.join(conn, term, day)
    return verdict


def first_message(conn: sqlite3.Connection, term: str, day: date, s: Settings) -> str:
    """What we already know, for free, so the agent doesn't spend a tool round on it."""
    row = db.term_row(conn, term) or {}
    lines = [f'Term: "{term}". Today is {day}.']
    if row:
        lines.append(f"Scout today: {row['scout_reason']}")
        lines.append(
            f"In our daily sample: first seen {row['first_seen']}, found by the Scout on "
            f"{db.scout_days(conn, term)} days."
        )
    earlier = db.latest_investigation(conn, term)
    if earlier:
        lines.append(
            f"Your earlier verdict ({earlier['day']}): {earlier['verdict']} "
            f"({earlier['kind']}). {earlier['reason']}"
        )
    lines.append(
        f"Budget: {s.investigator_posts_per_term} sampled posts, a few web searches (shared "
        f"with the Decoder), at most "
        f"{s.investigator_max_rounds} turns. Tools look back at most {s.history_max_days} days."
    )
    return "\n".join(lines)
