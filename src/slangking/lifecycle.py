"""Lifecycle Manager: follows every term marked rising, and reports what happened to it.

The watchlist (db table `watchlist`): a term joins when the Investigator marks it rising.
Once a day the daemon re-checks the terms that are due. Each check is an agent run (the
shared agent_loop.py) with the Investigator's tools plus watch_history, answering its own
checklist. Code measures; the agent decides where the term is now:

- still_rising / peaking: keep watching; the agent chooses when to look again.
- took_off (most people know it now: a success), dead (it spread, then faded) or
  false_alarm (it never really rose): the term leaves the watchlist.

Everything that happens to the list goes to `lifecycle_feedback`, the Improver's inbox:
joined, changed (the verdict differs from the last one) and left. A `left` report holds the
term's whole lifecycle, so the Improver can learn which first signals were right or wrong.
"""

import re
import sqlite3
import threading
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel

from slangking import bluesky_tools, db
from slangking.agent_loop import Models, build_agent_loop, run_loop, save_trace, tool_call_log
from slangking.budget import BudgetGuard
from slangking.checklists import Checklist, answer_model, fields_of, render
from slangking.config import Settings
from slangking.investigator_tools import Probe, make_tools
from slangking.lifecycle_tools import watch_history_tool
from slangking.lookups import Lookups
from slangking.prompts import LIFECYCLE_PROMPT
from slangking.safety import public_text
from slangking.schemas import LifecycleVerdict

EXITS = {"took_off", "dead", "false_alarm"}  # verdicts that take a term off the watchlist
# The numbers kept in feedback reports (counts and shares only: no handles, no post text).
SUMMARY_KEYS = (
    "weekly_mentions", "growth_ratio", "active_days", "new_accounts_this_week",
    "top_account_share", "question_post_count", "google_trends_score", "share_of_peak",
    "peak_weekly_mentions", "weeks_watched",
)  # fmt: skip


def verdict_model(checklist: Checklist) -> type[BaseModel]:
    """The answer tool, generated from the checklist: items, `other`, then LifecycleVerdict's
    fields."""
    return answer_model(checklist, "LifecycleVerdict", LifecycleVerdict.__doc__ or "",
                        tail=fields_of(LifecycleVerdict))  # fmt: skip


def join(conn: sqlite3.Connection, term: str, day: date) -> bool:
    """Put a term marked rising on the watchlist (once) and tell the Improver."""
    if not db.add_to_watchlist(conn, term, day):
        return False
    inv = db.latest_investigation(conn, term)
    report = {"term": term, "flagged_on": day.isoformat()}
    if inv:
        report["investigation"] = _investigation_summary(inv)
    db.save_feedback(conn, term, day, "joined", "rising", report)
    return True


def check(
    conn: sqlite3.Connection,
    term: str,
    day: date,
    models: Models,
    x: BudgetGuard,
    bluesky: BudgetGuard,
    lookups: Lookups,
    lock: threading.Lock,
    settings: Settings,
    blocklist: re.Pattern,
    checklist: Checklist,
    on_step: Callable[[str, dict], None] | None = None,
) -> BaseModel | None:
    """Re-check one watched term: save the verdict, move it on the watchlist, and write
    feedback. None = no answer (it stays due and is tried again next pass)."""
    probe = Probe(posts_left=settings.lifecycle_posts_per_term, term=term)
    if settings.bluesky_source == "live":  # real Bluesky: its own tools
        tools = bluesky_tools.investigator_tools(
            conn, bluesky, lookups, day, probe, settings.history_max_days, lock
        )
    else:
        tools = make_tools(conn, x, bluesky, lookups, day, probe, settings.history_max_days, lock)
    tools.append(
        watch_history_tool(conn, term, day, probe, x, bluesky, lock, settings.history_max_days)
    )
    system_prompt = LIFECYCLE_PROMPT + "\n\n" + render(checklist)
    graph = build_agent_loop(
        conn,
        models,
        tools,
        verdict_model(checklist),
        lambda: probe.posts_left > 0,
        settings.lifecycle_max_rounds,
        system_prompt,
        "lifecycle",
    )
    final = run_loop(graph, term, first_message(conn, term, day, settings), on_step)
    db.save_tool_calls(conn, "lifecycle", term, day, tool_call_log(final["messages"]))
    save_trace(conn, "lifecycle", term, day, system_prompt, final, "LifecycleVerdict")

    verdict = final["answer"]
    if verdict is None:
        return None
    # Its texts reach the Improver (and later maybe the website): no handles, no listed words.
    handles = {p.author_handle.removesuffix(".bsky.social") for p in probe.seen.values()}
    verdict.reason = public_text(verdict.reason, handles, blocklist)
    verdict.other = public_text(verdict.other, handles, blocklist)
    for item in checklist.items:
        field = f"{item.name}_evidence"
        setattr(verdict, field, public_text(getattr(verdict, field), handles, blocklist))

    checks = db.lifecycle_checks_for(conn, term)
    before = checks[-1]["verdict"] if checks else "rising"
    leaving = verdict.verdict in EXITS
    next_check = None if leaving else day + timedelta(days=verdict.next_check_in_days)
    db.save_lifecycle_check(
        conn, term=term, day=day, verdict=verdict.verdict, reason=verdict.reason,
        confidence=verdict.confidence, signals=probe.signals, next_check_on=next_check,
        tool_rounds=final["rounds"], model=models.name, created_at=_now(),
    )  # fmt: skip
    db.save_checklist_run(conn, "lifecycle", term, day, checklist, probe.signals,
                          verdict.model_dump(), models.name)  # fmt: skip
    if leaving:
        db.leave_watchlist(conn, term, verdict.verdict, day)
        db.save_feedback(conn, term, day, "left", verdict.verdict, lifecycle_report(conn, term))
    else:
        db.set_next_check(conn, term, next_check)
        if verdict.verdict != before:
            change = {"term": term, "from": before, "to": verdict.verdict,
                      "reason": verdict.reason, "signals": _summary(probe.signals)}  # fmt: skip
            db.save_feedback(conn, term, day, "changed", verdict.verdict, change)
    return verdict


def run_due(
    conn: sqlite3.Connection,
    day: date,
    check_one: Callable[[str], BaseModel | None],  # check(...) for one term
    max_checks: int,  # MAX_LIFECYCLE_CHECKS_PER_DAY: a cost cap
) -> dict[str, str]:
    """One daily pass: watch any rising term not yet on the list, then check the due ones,
    longest waiting first. Terms over the cap stay due for tomorrow. Returns {term: verdict}."""
    for term in db.unwatched_rising(conn):  # e.g. flagged before the watchlist existed
        join(conn, term, day)
    out = {}
    for term in db.due_watchlist(conn, day)[:max_checks]:
        verdict = check_one(term)
        out[term] = verdict.verdict if verdict else "no answer"
    return out


def lifecycle_report(conn: sqlite3.Connection, term: str) -> dict:
    """The term's whole lifecycle, for the Improver: how it was found, every verdict and
    the numbers behind it, and how it ended. Counts and scrubbed texts only."""
    row = db.term_row(conn, term) or {}
    watch = db.watch_row(conn, term) or {}
    invs = db.investigations_for(conn, term)
    checks = db.lifecycle_checks_for(conn, term)
    dec = db.latest_decoding(conn, term)
    flagged = next((i["day"] for i in invs if i["verdict"] == "rising"), None)
    report = {
        "term": term,
        "outcome": watch.get("outcome"),
        "scout": {"first_seen": row.get("first_seen"), "reason": row.get("scout_reason")},
        "investigations": [_investigation_summary(i) for i in invs],
        "decoding": dec and {"day": dec["day"], "meaning": dec["meaning"],
                             "confidence": dec["confidence"]},
        "published_on": db.publication_days(conn, term),
        "checks": [
            {"day": c["day"], "verdict": c["verdict"], "reason": c["reason"],
             "confidence": c["confidence"], "signals": _summary(c["signals"])}
            for c in checks
        ],
        "watched": {"from": watch.get("added_on"), "to": watch.get("left_on"),
                    "days": _days(watch.get("added_on"), watch.get("left_on"))},
    }  # fmt: skip
    if watch.get("outcome") == "took_off":  # the headline metric: days of warning we gave
        report["lead_time_days"] = _days(flagged, watch.get("left_on"))
    return report


def daemon(
    run_pass: Callable[[date], None],
    hour: int,
    now: Callable[[], datetime] = datetime.now,
    sleep: Callable[[float], None] = time.sleep,
    keep_going: Callable[[], bool] = lambda: True,
) -> None:
    """Run forever: wake every hour, and once a day (from `hour` on) run one pass. Started
    late, it catches up at once. Restarting on a day already done is cheap: a pass only
    checks terms that are due, and checked terms are moved to a later day."""
    done: date | None = None
    while keep_going():
        current = now()
        if current.date() != done and current.hour >= hour:
            run_pass(current.date())
            done = current.date()
        sleep(3600)


def first_message(conn: sqlite3.Connection, term: str, day: date, s: Settings) -> str:
    """What we already know, for free, so the agent doesn't spend a tool round on it."""
    lines = [f'Term: "{term}". Today is {day}. It is on the watchlist: re-check it.']
    dec = db.latest_decoding(conn, term)
    if dec:
        lines.append(f"Its meaning (from the Decoder): {dec['meaning']}")
    lines.append(
        f"Budget: {s.lifecycle_posts_per_term} sampled posts, a few web searches (shared per "
        f"term), at most {s.lifecycle_max_rounds} turns. Tools look back at most "
        f"{s.history_max_days} days; watch_history has the longer story."
    )
    return "\n".join(lines)


def _investigation_summary(inv: dict) -> dict:
    return {"day": inv["day"], "verdict": inv["verdict"], "kind": inv["kind"],
            "reason": inv["reason"], "confidence": inv["confidence"],
            "signals": _summary(inv["signals"])}  # fmt: skip


def _summary(signals: dict) -> dict:
    return {k: signals[k] for k in SUMMARY_KEYS if k in signals}


def _days(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def _now() -> str:
    return datetime.now(UTC).isoformat()
