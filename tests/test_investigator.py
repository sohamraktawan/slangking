"""The Investigator: its tools on mock data (no LLM), and the agent with scripted LLMs."""

from datetime import date, timedelta

from fakes import Env, FakeLLM, ScriptedAgentLLM, item_fields, rising_verdict, tool_call
from langchain_core.messages import AIMessage, HumanMessage

from slangking import db
from slangking.agent_loop import Models, thinking_text, trace_steps
from slangking.investigator import investigate
from slangking.investigator_tools import Probe, growth_ratio, make_tools, weekly_sums

DAY = date(2026, 11, 10)


def _tools(env: Env, posts: int = 60) -> tuple[dict, Probe]:
    probe = Probe(posts_left=posts)
    tools = make_tools(env.conn, env.x, env.bluesky, env.lookups, DAY, probe, 28, env.lock)
    return {t.name: t for t in tools}, probe


def _verdict(**fields) -> dict:
    """The agent's RisingVerdict tool call, with every checklist item answered."""
    base = {"verdict": "rising", "kind": "new_slang", "reason": "grows fast", "confidence": 0.8}
    items = item_fields(Env().investigator_checklist)
    return tool_call("RisingVerdict", **{**items, **base, **fields})


def _run(env: Env, term: str, *script, conclude=None):
    db.save_candidate(env.conn, term, "seen in 5 posts by 5 accounts today. unknown: new", DAY, [])
    agent = ScriptedAgentLLM(*script)
    final = FakeLLM(conclude or (lambda _: None))
    models = Models(agent, final, "fake", "fake")
    verdict = investigate(env.conn, term, DAY, models, env.x, env.bluesky, env.lookups,
                          env.lock, env.settings, env.blocklist,
                          env.investigator_checklist)  # fmt: skip
    return verdict, agent, final


# --- tools ---------------------------------------------------------------------------------


def test_post_history_shows_growth_and_is_free() -> None:
    env = Env()
    tools, probe = _tools(env)
    text = tools["post_history"].invoke({"term": "evalbaiting", "days": 10})
    rows = probe.signals["posts_per_day"]
    assert [r["day"] for r in rows][-1] == DAY.isoformat() and len(rows) == 10
    assert rows[-1]["x"] > rows[-4]["x"] > 0 and rows[0]["x"] == 0  # starts on day 5
    assert "First day with any use: 2026-11-06" in text
    assert probe.posts_left == 60  # counts read no posts


def test_post_history_says_when_a_term_predates_the_window() -> None:
    tools, _ = _tools(Env())
    assert "already in use on" in tools["post_history"].invoke({"term": "lgtm", "days": 3})


def test_account_history_spots_one_person_and_spam() -> None:
    env = Env()

    def accounts(term: str) -> dict:
        tools, probe = _tools(env)  # a fresh budget per term
        tools["account_history"].invoke({"term": term})
        assert "tensor_tess" not in str(probe.signals)  # signals are public: no handles
        return probe.signals["accounts"]

    tess = accounts("absolutely tensored")
    assert tess["top_account_share"] > 0.3 and tess["distinct_text_share"] < 0.2
    assert accounts("gptcoin")["new_account_share"] == 1.0
    real = accounts("context goblin")
    assert real["accounts"] > 10 and real["new_account_share"] == 0.0


def test_question_history_and_replies_on_x() -> None:
    env = Env()
    tools, probe = _tools(env)
    tools["question_history"].invoke({"term": "evalbaiting"})
    assert probe.signals["questions_per_day"][-1]["count"] > 0
    post_id = next(k for k in probe.seen if k.startswith("x:"))
    text = tools["get_replies"].invoke({"post_id": post_id})
    assert "replies" in text and probe.posts_left < 60


def test_web_and_reference_lookups_need_no_llm() -> None:
    env = Env()  # mock lookups are built without any LLM
    tools, probe = _tools(env)
    assert "3 pages" in tools["web_search"].invoke({"term": "rizz"})
    assert "40 arXiv papers" in tools["reference_lookup"].invoke({"term": "sparse grafting"})
    assert "Orca Labs" in tools["reference_lookup"].invoke({"term": "orca-9"})
    assert probe.signals["reference"]["entries"][0]["label"] == "Orca-9"


# --- the agent ------------------------------------------------------------------------------


def test_verdict_is_saved_with_its_signals() -> None:
    env = Env()
    script = [
        [tool_call("post_history", term="context goblin"),
         tool_call("account_history", term="context goblin")],  # parallel
        [_verdict(reason="@tensor_tess aside, it grows")],
    ]  # fmt: skip
    verdict, agent, final = _run(env, "context goblin", *script)
    assert verdict.verdict == "rising" and agent.calls == 2 and final.prompts == []
    inv = db.latest_investigation(env.conn, "context goblin")
    assert {"posts_per_day", "accounts", "weekly_mentions", "top_account_share"} <= set(
        inv["signals"]
    )
    assert "tensor_tess" not in inv["reason"]  # public text names no one
    assert db.term_row(env.conn, "context goblin")["status"] == "rising"
    calls = env.conn.execute("SELECT tool FROM agent_tool_calls").fetchall()
    assert [c[0] for c in calls] == ["post_history", "account_history", "RisingVerdict"]


def test_too_early_comes_back_on_the_day_it_chose() -> None:
    env = Env()
    _run(env, "vibe fork", [_verdict(verdict="too_early", recheck_in_days=3)])
    assert db.term_row(env.conn, "vibe fork")["recheck_on"] == "2026-11-13"
    assert db.due_rechecks(env.conn, DAY + timedelta(days=2)) == []
    assert db.due_rechecks(env.conn, DAY + timedelta(days=3)) == ["vibe fork"]


def test_an_agent_that_stops_without_answering_is_asked_once() -> None:
    env = Env()
    forced = rising_verdict(verdict="not_rising", kind="jargon", reason="papers", confidence=0.9)
    verdict, _, final = _run(env, "sparse grafting", "I think it's jargon.",
                             conclude=lambda _: forced)  # fmt: skip
    assert verdict.kind == "jargon" and len(final.prompts) == 1
    assert "I think it's jargon." in final.prompts[0]  # it sees the whole conversation
    purposes = [r[0] for r in env.conn.execute("SELECT purpose FROM llm_calls")]
    assert purposes == ["investigator", "investigator_final"]


def test_a_malformed_answer_is_asked_again() -> None:
    env = Env()
    forced = rising_verdict(verdict="rising", kind="new_slang", reason="r", confidence=0.6)
    verdict, _, final = _run(env, "yapflation", [_verdict(verdict="maybe")],
                             conclude=lambda _: forced)  # fmt: skip
    assert verdict.model_dump() == forced.model_dump() and len(final.prompts) == 1


def test_budget_used_up_goes_straight_to_the_answer() -> None:
    env = Env(investigator_posts_per_term=5)
    forced = rising_verdict(verdict="too_early", kind="other", reason="r", confidence=0.3)
    script = [[tool_call("account_history", term="yapflation")], [_verdict()]]
    verdict, agent, _ = _run(env, "yapflation", *script, conclude=lambda _: forced)
    assert agent.calls == 1 and verdict.model_dump() == forced.model_dump()  # no second turn


def test_no_answer_leaves_the_status_alone() -> None:
    env = Env()
    verdict, _, _ = _run(env, "yapflation", "no idea")
    assert verdict is None
    assert db.term_row(env.conn, "yapflation")["status"] == "candidate"


def test_the_checklist_is_logged_with_version_knobs_and_signals() -> None:
    env = Env()
    script = [[tool_call("post_history", term="context goblin")],
              [_verdict(growth="no", growth_evidence="@tensor_tess posts flat, but I judge"
                        " it rising anyway")]]  # fmt: skip
    verdict, _, _ = _run(env, "context goblin", *script)
    [run] = db.checklist_runs(env.conn, "investigator")
    assert run["checklist_version"] == "investigator_v2" and run["knobs_version"] == "knobs_v2"
    assert run["knobs"]["max_top_share"] == 0.5
    assert run["signals"]["weekly_mentions"] and "active_days" in run["signals"]
    assert run["verdict"] == "rising"  # it went against the growth guide: saved as given
    assert run["answers"]["growth"] == "no"
    assert "tensor_tess" not in run["answers"]["growth_evidence"]  # evidence is cleaned


def test_checklist_signal_tools() -> None:
    env = Env()
    tools, probe = _tools(env)
    text = tools["post_history"].invoke({"term": "evalbaiting"})
    assert "weekly_mentions" in text and len(probe.signals["weekly_mentions"]) == 4
    assert probe.signals["weekly_mentions"][-1] > probe.signals["weekly_mentions"][-2]
    assert probe.signals["active_days"] == 5  # evalbaiting starts on day 6
    tools["question_history"].invoke({"term": "evalbaiting"})
    assert probe.signals["question_post_count"] > 0
    tools["account_history"].invoke({"term": "context goblin"})
    assert probe.signals["new_accounts_this_week"] > 0
    assert "not available" not in tools["trends_lookup"].invoke({"term": "rizz"})
    assert probe.signals["google_trends_score"] == 65


def test_weekly_sums_end_today_and_drop_a_partial_week() -> None:
    assert weekly_sums([1] * 3 + [0] * 7 + [2] * 7) == [0, 14]
    assert weekly_sums([5] * 6) == []


def test_public_text_names_no_one() -> None:
    import re

    from slangking.safety import public_text

    words = re.compile(r"badword")
    text = "@tensor_tess and lazy_agent4 wrote most; ok"
    assert public_text(text, {"lazy_agent4"}, words) == "someone and someone wrote most; ok"
    assert public_text("a badword here", set(), words) == "(hidden: matched the word list)"


def test_growth_ratio_is_this_week_vs_last_week() -> None:
    assert growth_ratio([0] * 27 + [30]) == 31.0  # brand new: +1 smoothing, no division by 0
    assert growth_ratio([5] * 14) == 1.0  # flat
    assert growth_ratio([10] * 7 + [5] * 7) == 0.5  # falling


def test_post_history_returns_growth_ratio() -> None:
    env = Env()
    tools, probe = _tools(env)
    out = tools["post_history"].invoke({"term": "context goblin"})
    assert "growth_ratio" in out and probe.signals["growth_ratio"] > 2


# --- trace ---------------------------------------------------------------------------------


def test_the_whole_run_is_traced_with_full_tool_results() -> None:
    env = Env()
    script = [[tool_call("post_history", term="context goblin")], [_verdict()]]
    _run(env, "context goblin", *script)
    rows = db.traces(env.conn, f"investigator:{DAY}:context goblin")
    kinds = [r["kind"] for r in rows]
    assert kinds == ["system", "prompt", "tool_call", "tool_result", "answer"]
    assert "CHECKLIST" in rows[0]["content"] and 'Term: "context goblin"' in rows[1]["content"]
    result = rows[3]["content"]["result"]
    assert len(result) > 500 and "growth_ratio" in result  # full, not cut to 500 chars
    assert rows[4]["content"]["args"]["verdict"] == "rising"


def test_a_forced_answer_is_traced() -> None:
    env = Env()
    forced = rising_verdict(verdict="not_rising", kind="jargon", reason="papers", confidence=0.9)
    _run(env, "sparse grafting", "I think it's jargon.", conclude=lambda _: forced)
    rows = db.traces(env.conn)
    assert [r["kind"] for r in rows][-2:] == ["text", "forced"]
    assert rows[-1]["content"]["answer"]["kind"] == "jargon"


def test_thinking_blocks_become_trace_rows() -> None:
    msg = AIMessage(
        [{"type": "thinking", "thinking": "It doubled in 3 days.", "signature": "s"},
         {"type": "text", "text": "Checking accounts."}],
        tool_calls=[tool_call("account_history", term="x")],
    )  # fmt: skip
    assert thinking_text(msg) == "It doubled in 3 days."
    steps = trace_steps("sys", {"messages": [HumanMessage("go"), msg], "answer": None}, "V")
    assert [s["kind"] for s in steps] == ["system", "prompt", "thinking", "text", "tool_call"]


def test_term_story_shows_tool_calls_results_and_answer() -> None:
    from slangking.trace_report import term_story

    env = Env()
    script = [[tool_call("post_history", term="context goblin")], [_verdict()]]
    _run(env, "context goblin", *script)
    story = term_story(env.conn, "context goblin")
    assert "### Investigator" in story and "**Calls `post_history`**" in story
    assert "growth_ratio" in story and "| growth | yes |" in story
    assert "System prompt 1" in story and "CHECKLIST" in story  # printed once, in the appendix
    assert "Never a candidate" in term_story(env.conn, "nope")


def test_web_searches_are_capped_per_term_and_refusals_logged() -> None:
    env = Env()
    probe = Probe(posts_left=60, term="rizz")
    tools = {t.name: t for t in make_tools(env.conn, env.x, env.bluesky, env.lookups, DAY,
                                            probe, 28, env.lock)}  # fmt: skip
    for query in ("rizz", "rizz", "rizz meaning", "rizz slang"):  # the repeat is cached: free
        assert "pages" in tools["web_search"].invoke({"term": query})
    assert "limit for this term reached" in tools["web_search"].invoke({"term": "rizz origin"})
    assert db.paid_web_searches(env.conn, "rizz", DAY) == 3
    assert db.refused_web_searches(env.conn, DAY) == [
        {"term": "rizz", "agent": "investigator", "query": "rizz origin"}
    ]
