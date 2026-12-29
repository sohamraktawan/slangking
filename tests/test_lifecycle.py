"""The Lifecycle Manager: watchlist, checks with a scripted LLM, feedback, and the daemon."""

from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from fakes import Env, FakeLLM, ScriptedAgentLLM, item_fields, tool_call

from slangking import db, lifecycle
from slangking.agent_loop import Models
from slangking.checklists import load_checklist
from slangking.investigator import investigate
from slangking.investigator_tools import SIGNAL_SOURCES, Probe
from slangking.lifecycle_tools import WATCH_SIGNALS, watch_history_tool

DAY = date(2026, 11, 20)


def lifecycle_checklist():
    """The shipped checklist (the test also checks that it loads)."""
    return load_checklist(Path("config/checklists/lifecycle_v1.yaml"), Path("config/knobs.yaml"),
                          "lifecycle", {**SIGNAL_SOURCES, **WATCH_SIGNALS})  # fmt: skip


def _flagged(env: Env, term: str, day: date, weekly: list[int] | None = None) -> None:
    """A term the Investigator marked rising on `day`, on the watchlist."""
    db.save_candidate(env.conn, term, "seen in 5 posts by 5 accounts today", day, [])
    db.save_investigation(
        env.conn, term=term, day=day, verdict="rising", kind="new_slang", reason="grows fast",
        confidence=0.8, recheck_on=None, tool_rounds=2, model="fake", created_at="t",
        signals={"weekly_mentions": weekly or [2, 12], "growth_ratio": 4.3},
    )  # fmt: skip
    db.set_status(env.conn, term, "rising", "grows fast", day)
    lifecycle.join(env.conn, term, day)


def _check(env: Env, term: str, day: date, verdict: str, **extra):
    checklist = lifecycle_checklist()
    answer = tool_call("LifecycleVerdict", **item_fields(checklist), verdict=verdict,
                       reason=f"it is {verdict}", confidence=0.7, **extra)  # fmt: skip
    agent = ScriptedAgentLLM([tool_call("watch_history"), tool_call("post_history", term=term)],
                             [answer])  # fmt: skip
    models = Models(agent, FakeLLM(lambda _: None), "fake", "fake")
    return lifecycle.check(env.conn, term, day, models, env.x, env.bluesky, env.lookups,
                           env.lock, env.settings, env.blocklist, checklist)  # fmt: skip


def test_a_rising_verdict_joins_the_watchlist() -> None:
    env = Env()
    db.save_candidate(env.conn, "context goblin", "seen in 5 posts", DAY, [])
    items = item_fields(env.investigator_checklist)
    verdict = tool_call("RisingVerdict", **items, verdict="rising", kind="new_slang",
                        reason="grows", confidence=0.8)  # fmt: skip
    models = Models(ScriptedAgentLLM([verdict]), FakeLLM(lambda _: None), "fake", "fake")
    investigate(env.conn, "context goblin", DAY, models, env.x, env.bluesky, env.lookups,
                env.lock, env.settings, env.blocklist, env.investigator_checklist)  # fmt: skip
    watch = db.watch_row(env.conn, "context goblin")
    assert watch["status"] == "watching" and watch["next_check_on"] == "2026-11-21"
    assert [f["kind"] for f in db.feedback(env.conn)] == ["joined"]
    assert not lifecycle.join(env.conn, "context goblin", DAY)  # only once


def test_still_rising_keeps_watching_and_reports_the_change() -> None:
    env = Env()
    _flagged(env, "context goblin", DAY)
    v = _check(env, "context goblin", DAY + timedelta(days=1), "still_rising",
               next_check_in_days=4)  # fmt: skip
    assert v.verdict == "still_rising"
    assert db.watch_row(env.conn, "context goblin")["next_check_on"] == "2026-11-25"
    [check] = db.lifecycle_checks_for(env.conn, "context goblin")
    assert "share_of_peak" in check["signals"] and "weekly_mentions" in check["signals"]
    changed = db.feedback(env.conn)[-1]
    assert (changed["kind"], changed["report"]["from"], changed["report"]["to"]) == (
        "changed",
        "rising",
        "still_rising",
    )


def test_a_false_alarm_leaves_with_its_whole_lifecycle() -> None:
    env = Env()
    _flagged(env, "context goblin", DAY)
    _check(env, "context goblin", DAY + timedelta(days=2), "still_rising")
    _check(env, "context goblin", DAY + timedelta(days=5), "false_alarm")
    watch = db.watch_row(env.conn, "context goblin")
    assert (watch["status"], watch["outcome"], watch["next_check_on"]) == (
        "left",
        "false_alarm",
        None,
    )
    left = db.feedback(env.conn)[-1]
    assert left["kind"] == "left" and left["verdict"] == "false_alarm"
    report = left["report"]
    assert report["investigations"][0]["verdict"] == "rising"
    assert [c["verdict"] for c in report["checks"]] == ["still_rising", "false_alarm"]
    assert report["watched"]["days"] == 5 and "lead_time_days" not in report
    assert db.due_watchlist(env.conn, DAY + timedelta(days=30)) == []  # never checked again


def test_took_off_reports_the_lead_time() -> None:
    env = Env()
    _flagged(env, "context goblin", DAY)
    _check(env, "context goblin", DAY + timedelta(days=12), "took_off")
    report = db.feedback(env.conn)[-1]["report"]
    assert report["outcome"] == "took_off" and report["lead_time_days"] == 12


def test_run_due_checks_only_due_terms_within_the_cap() -> None:
    env = Env()
    for term, offset in (("a", 1), ("b", 1), ("c", 9)):
        db.add_to_watchlist(env.conn, term, DAY + timedelta(days=offset - 1))
    db.save_candidate(env.conn, "old rising", "seen", DAY, [])
    db.set_status(env.conn, "old rising", "published", "", DAY)  # flagged before the list
    checked = []

    def check_one(term: str):
        checked.append(term)
        return SimpleNamespace(verdict="still_rising")

    out = lifecycle.run_due(env.conn, DAY + timedelta(days=1), check_one, max_checks=1)
    assert out == {"a": "still_rising"} and checked == ["a"]  # b over the cap, c not due
    assert db.watch_row(env.conn, "old rising")["status"] == "watching"  # caught up


def test_watch_history_compares_this_week_with_the_best_week() -> None:
    env = Env()
    _flagged(env, "unheard of", DAY, weekly=[10, 40])  # the mock has no posts for it now
    probe = Probe(posts_left=10, term="unheard of")
    tool = watch_history_tool(env.conn, "unheard of", DAY + timedelta(days=14), probe, env.x,
                              env.bluesky, env.lock)  # fmt: skip
    text = tool.invoke({})
    assert "Flagged rising on 2026-11-20" in text
    assert probe.signals["peak_weekly_mentions"] == 40
    assert probe.signals["share_of_peak"] == 0.0 and probe.signals["weeks_watched"] == 2.0


def test_daemon_runs_one_pass_a_day_from_its_hour() -> None:
    wakes = [  # what the clock says each time the daemon wakes up (hourly)
        datetime(2026, 12, 1, 5),  # before 6:00: wait
        datetime(2026, 12, 1, 7),  # run today's pass
        datetime(2026, 12, 1, 8),  # already done today
        datetime(2026, 12, 2, 6),  # a new day: run
        datetime(2026, 12, 2, 9),
    ]
    clock, turns = iter(wakes), iter(wakes)  # stop after the last wake
    passes: list[date] = []
    lifecycle.daemon(passes.append, hour=6, now=lambda: next(clock), sleep=lambda s: None,
                     keep_going=lambda: next(turns, None) is not None)  # fmt: skip
    assert passes == [date(2026, 12, 1), date(2026, 12, 2)]


def test_watch_history_finds_a_peak_between_checks() -> None:
    """agent drip peaks around Nov 10 and fades: a term that joined late must not count
    'this week' as its peak."""
    env = Env()
    _flagged(env, "agent drip", date(2026, 11, 7), weekly=[0, 12])
    probe = Probe(posts_left=10, term="agent drip")
    tool = watch_history_tool(env.conn, "agent drip", date(2026, 11, 18), probe, env.x,
                              env.bluesky, env.lock)  # fmt: skip
    tool.invoke({})
    assert probe.signals["peak_weekly_mentions"] > 683  # its best 7 days were before this week
    assert probe.signals["share_of_peak"] == 0.67


def test_rolling_week() -> None:
    from slangking.lifecycle_tools import rolling_week

    assert rolling_week([1] * 7) == [7]
    assert rolling_week([0, 0, 0, 0, 0, 0, 10, 0]) == [10, 10]
