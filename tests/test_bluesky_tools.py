"""The agents' Bluesky tools against fake HTTP responses (httpx.MockTransport): no network,
no LLM. Plus: tool errors reach the agent as text, and live settings pick these tools."""

import threading
from datetime import date

import httpx
from fakes import Env, FakeLLM, ScriptedAgentLLM, tool_call
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from slangking import bluesky_tools, db
from slangking.agent_loop import tool_error
from slangking.budget import BudgetGuard
from slangking.decoder_tools import Evidence
from slangking.investigator_tools import Probe
from slangking.sources.bluesky import BlueskySource

DAY = date(2026, 12, 21)


def post(i: int, text: str, author: int, day: str = "2026-12-21") -> dict:
    return {
        "uri": f"at://did:plc:a{author}/app.bsky.feed.post/rk{i}",
        "author": {"did": f"did:plc:a{author}", "handle": f"user{author}.bsky.social",
                   "createdAt": "2024-01-01T00:00:00Z"},
        "record": {"text": text, "createdAt": f"{day}T10:00:00Z"},
    }  # fmt: skip


# Posts with "glazemaxxing" per day: rising, with a question and a repeat author.
DAYS = {
    "2026-12-19": [post(1, "glazemaxxing again", 1)],
    "2026-12-20": [post(2, "pure glazemaxxing", 2), post(3, "glazemaxxing lol", 2)],
    "2026-12-21": [post(4, "what does glazemaxxing mean?", 3), post(5, "glazemaxxing", 4),
                   post(6, "so much glazemaxxing", 5)],
}  # fmt: skip


def handler(seen: list[httpx.Request]):
    def handle(r: httpx.Request) -> httpx.Response:
        seen.append(r)
        method = r.url.path.rsplit("/", 1)[-1]
        if method == "app.bsky.feed.searchPosts":
            return httpx.Response(200, json={"posts": DAYS.get(r.url.params["since"][:10], [])})
        if method == "app.bsky.feed.getPostThread":
            return httpx.Response(200, json={"thread": {"replies": [
                {"post": post(9, "it means hyping something too hard", 7)}]}})  # fmt: skip
        if method == "app.bsky.actor.getProfile":
            return httpx.Response(200, json={"handle": "user3.bsky.social", "description": "ML",
                                             "followersCount": 12,
                                             "createdAt": "2023-01-01T00:00:00Z"})  # fmt: skip
        if method == "app.bsky.feed.getAuthorFeed":
            return httpx.Response(200, json={"feed": [
                {"post": post(10, "an older post", 3, day="2026-11-01")}]})  # fmt: skip
        return httpx.Response(404)

    return handle


def setup(cap_pages: int = 1):
    seen: list[httpx.Request] = []
    client = httpx.Client(transport=httpx.MockTransport(handler(seen)))
    conn = db.connect(":memory:")
    guard = BudgetGuard(BlueskySource(count_pages_per_day=cap_pages, client=client), conn,
                        1000, 0.0)  # fmt: skip
    return conn, guard, seen


def investigator(posts_left: int = 60):
    conn, guard, seen = setup()
    probe = Probe(posts_left=posts_left)
    tools = bluesky_tools.investigator_tools(conn, guard, None, DAY, probe, 28, threading.Lock())
    return {t.name: t for t in tools}, probe, seen, conn


def test_post_history_counts_posts_and_accounts_per_day():
    tools, probe, _, _ = investigator()
    out = tools["post_history"].invoke({"term": "glazemaxxing", "days": 3})
    assert "2026-12-20: 2 / 1" in out  # 2 posts, 1 account
    assert "2026-12-21: 3 / 3" in out
    assert probe.signals["posts_per_day"][-1] == {"day": "2026-12-21", "x": 0, "bluesky": 3}
    assert probe.signals["active_days"] == 3
    assert "Note:" not in out  # no day hit the cap
    assert probe.posts_left == 60  # scans are free


def test_capped_days_are_flagged(monkeypatch):
    monkeypatch.setattr("slangking.sources.bluesky.PAGE", 2)  # cap = 2 posts a day
    conn, guard, _ = setup()
    tools = bluesky_tools.investigator_tools(conn, guard, None, DAY, Probe(posts_left=9), 28,
                                             threading.Lock())  # fmt: skip
    out = {t.name: t for t in tools}["post_history"].invoke({"term": "glazemaxxing", "days": 3})
    assert "2 day(s) hit that cap" in out


def test_questions_accounts_and_replies_share_one_search_per_day():
    tools, probe, seen, _ = investigator()
    q = tools["question_history"].invoke({"term": "glazemaxxing", "days": 3})
    assert "question_post_count (last 7 days): 1" in q
    assert "[bluesky:rk4]" in q  # short id, not the at:// URI
    a = tools["account_history"].invoke({"term": "glazemaxxing", "days": 3})
    assert "6 posts from 5 accounts" in a
    assert probe.signals["top_account_share"] == 0.33
    searches = [r for r in seen if r.url.path.endswith("searchPosts")]
    assert len(searches) == 3  # one per day, reused by both tools
    r = tools["get_replies"].invoke({"post_id": "bluesky:rk4"})
    assert "hyping something" in r
    assert seen[-1].url.params["uri"] == "at://did:plc:a3/app.bsky.feed.post/rk4"


def test_scan_reads_are_logged_without_using_the_daily_cap():
    tools, _, _, conn = investigator()
    tools["post_history"].invoke({"term": "glazemaxxing", "days": 3})
    row = conn.execute("SELECT endpoint, query, posts_returned FROM api_usage").fetchone()
    assert tuple(row) == ("term_scan", "glazemaxxing 2026-12-19..2026-12-21 (6 scanned)", 0)


def test_decoder_search_replies_and_account():
    conn, guard, seen = setup()
    evidence = Evidence(posts_left=40)
    tools = {t.name: t for t in bluesky_tools.decoder_tools(conn, guard, None, evidence, DAY,
                                                             threading.Lock())}  # fmt: skip
    usage = tools["search_posts"].invoke({"term": "glazemaxxing"})
    assert "2 new posts" in usage and "what does" not in usage  # usage only
    questions = tools["search_posts"].invoke({"term": "glazemaxxing", "kind": "questions"})
    assert "[bluesky:rk4]" in questions
    account = tools["get_account"].invoke({"post_id": "bluesky:rk4"})
    assert "bio <post>ML</post>" in account and "an older post" in account  # latest posts, any day
    assert evidence.seen["bluesky:rk4"]["id"] == "at://did:plc:a3/app.bsky.feed.post/rk4"


def test_a_failing_tool_answers_the_agent_instead_of_crashing():
    @tool
    def boom() -> str:
        """Always fails."""
        raise httpx.ConnectError("no network")

    g = StateGraph(MessagesState)  # ToolNode only runs inside a graph
    g.add_node("tools", ToolNode([boom], handle_tool_errors=tool_error))
    g.add_edge(START, "tools")
    msg = AIMessage("", tool_calls=[tool_call("boom")])
    result = g.compile().invoke({"messages": [msg]})["messages"][-1]
    assert "Tool failed: ConnectError" in result.content and "missing, not zero" in result.content


def test_live_settings_give_the_investigator_bluesky_tools(monkeypatch):
    from slangking.agent_loop import Models
    from slangking.investigator import investigate

    env = Env(x_source="off", bluesky_source="live", lookups="live")
    called = []

    def fake_tools(*args):
        called.append(args)
        return []

    monkeypatch.setattr(bluesky_tools, "investigator_tools", fake_tools)
    db.save_candidate(env.conn, "glazemaxxing", "seen in 3 posts", DAY, [])
    models = Models(ScriptedAgentLLM(), FakeLLM(lambda _: None), "f", "f")
    investigate(env.conn, "glazemaxxing", DAY, models, env.x,
                env.bluesky, env.lookups, env.lock, env.settings, env.blocklist,
                env.investigator_checklist)  # fmt: skip
    assert called
