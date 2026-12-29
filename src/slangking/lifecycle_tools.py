"""The Lifecycle Manager's own tool: watch_history. Its other tools are the Investigator's
(see lifecycle.py), so a watched term is measured exactly like a new one.

watch_history reads our records (free): when the term was flagged rising and why, every
earlier lifecycle check, and the weekly mentions seen at each. It returns the signals
weeks_watched, peak_weekly_mentions and share_of_peak (this week / best week). Code measures;
the agent decides what the numbers mean.
"""

import sqlite3
import threading
from datetime import date, timedelta

from langchain_core.tools import BaseTool, tool

from slangking import db
from slangking.budget import BudgetGuard
from slangking.investigator_tools import WEEK, Probe

COMMUNITY = "lifecycle"  # how its reads show up in api_usage

# Checklist signal -> the tool that returns it (shown in the prompt; checked at startup).
WATCH_SIGNALS = {
    "share_of_peak": "from watch_history",
    "peak_weekly_mentions": "from watch_history",
    "weeks_watched": "from watch_history",
}


def watch_history_tool(
    conn: sqlite3.Connection,
    term: str,
    day: date,
    probe: Probe,
    x: BudgetGuard,
    bluesky: BudgetGuard,
    lock: threading.Lock,
    max_days: int = 28,  # HISTORY_MAX_DAYS: how far back counts may look
) -> BaseTool:
    @tool
    def watch_history() -> str:
        """This term's lifecycle so far, from our records: when it was flagged rising and
        why, every earlier lifecycle check, and the signals weeks_watched,
        peak_weekly_mentions and share_of_peak (this week's mentions / the best week seen
        since it was flagged). Free."""
        with lock:
            watch = db.watch_row(conn, term) or {"added_on": day.isoformat()}
            flagged = next(
                (i for i in db.investigations_for(conn, term) if i["verdict"] == "rising"), None
            )
            checks = db.lifecycle_checks_for(conn, term)
            # Daily counts from a week before it was flagged (at most max_days back), so the
            # best 7 days in a row since then are found even between two checks. Free.
            flagged_on = date.fromisoformat(flagged["day"] if flagged else watch["added_on"])
            since = min(max(flagged_on - timedelta(days=6), day - timedelta(days=max_days - 1)),
                        day - timedelta(days=6))  # fmt: skip
            counts = [g.count_term(term, since, day, day, COMMUNITY) for g in (x, bluesky)]
        daily = [sum(c[d] for c in counts) for d in sorted(counts[0])]
        rolling = rolling_week(daily)  # 7-day totals ending on each day; the last ends today
        this_week = rolling[-1]
        known = list(rolling)  # every 7-day total we have seen for this term
        if flagged:  # older weeks, from before this window
            known += flagged["signals"].get("weekly_mentions", [])
        for c in checks:
            known += c["signals"].get("weekly_mentions", [])
        peak = max(known)
        share = round(this_week / peak, 2) if peak else 0.0
        weeks = round((day - date.fromisoformat(watch["added_on"])).days / 7, 1)
        with lock:
            probe.signals["share_of_peak"] = share
            probe.signals["peak_weekly_mentions"] = peak
            probe.signals["weeks_watched"] = weeks

        lines = [f"Watched since {watch['added_on']} (weeks_watched: {weeks})."]
        if flagged:
            lines.append(f"Flagged rising on {flagged['day']}: {flagged['reason']}")
            weekly = flagged["signals"].get("weekly_mentions")
            if weekly:
                lines.append(f"Weekly mentions when flagged (oldest first): {weekly}")
        if checks:
            lines.append("Earlier lifecycle checks:")
            for c in checks:
                then = c["signals"].get("weekly_mentions", [])
                lines.append(
                    f"- {c['day']}: {c['verdict']} (confidence {c['confidence']:.2f}); "
                    f"that week: {then[-1] if then else '?'} mentions. {c['reason']}"
                )
        else:
            lines.append("No earlier lifecycle checks: this is the first.")
        lines.append(
            f"Weekly mentions now and at the best 7 days since {since}: {this_week}"
            f" vs {max(rolling)}"
        )
        lines.append(
            f"This week: {this_week} mentions. peak_weekly_mentions: {peak}. "
            f"share_of_peak: {share} (this week / best week)."
        )
        return "\n".join(lines)

    return watch_history


def rolling_week(daily: list[int]) -> list[int]:
    """7-day totals ending on each day (daily counts oldest first; at least 7 days)."""
    return [sum(daily[i - WEEK + 1 : i + 1]) for i in range(WEEK - 1, len(daily))]
