"""The Decoder: its tools on mock data (no LLM), and the agent with scripted LLMs."""

import re
from datetime import date

from fakes import Env, FakeLLM, ScriptedAgentLLM, tool_call

from slangking import db
from slangking.agent_loop import Models
from slangking.decoder import decode
from slangking.decoder_tools import Evidence, make_tools

DAY = date(2026, 11, 10)


class PicksFromResults(ScriptedAgentLLM):
    """Searches X, looks at one author's account, then answers using the ids it was shown."""

    def __init__(self, term: str = "ghost prompt", **answer):
        super().__init__()
        self.term, self.answer = term, answer

    def invoke(self, messages):
        tool_texts = [m.text for m in messages if getattr(m, "type", "") == "tool"]
        ids = re.findall(r"\[((?:x|bluesky):\w+)\]", "\n".join(tool_texts))
        if not tool_texts:
            self.script = [[tool_call("search_posts", term=self.term, platform="x"),
                            tool_call("web_search", term=self.term)]]  # fmt: skip
        elif len(tool_texts) == 2:
            self.script = [[tool_call("get_account", post_id=ids[0])]]
        else:
            fields = {"meaning": "a hidden prompt", "usage": "noun", "who_uses_it": "x",
                      "confidence": 0.5, "evidence_note": "posts", "safety": "safe",
                      "example_ids": [ids[0], ids[1], "x:made_up"]}  # fmt: skip
            self.script = [[tool_call("Decoding", **{**fields, **self.answer})]]
        return super().invoke(messages)


def _decode(env: Env, agent, term: str = "ghost prompt"):
    db.save_candidate(env.conn, term, "seen", DAY, [])
    models = Models(agent, FakeLLM(lambda _: None), "fake", "fake")
    return decode(env.conn, term, DAY, models, env.x, env.bluesky, env.lookups, env.lock,
                  env.settings)  # fmt: skip


def test_tools_search_both_platforms_replies_and_accounts() -> None:
    env = Env()
    evidence = Evidence(posts_left=40)
    tools = {t.name: t for t in make_tools(env.conn, env.x, env.bluesky, env.lookups,
                                            evidence, DAY, env.lock)}  # fmt: skip
    x_posts = tools["search_posts"].invoke({"term": "ghost prompt", "platform": "x"})
    assert "new posts" in x_posts and all(k.startswith("x:") for k in evidence.seen)
    tools["search_posts"].invoke({"term": "ghost prompt", "platform": "bluesky", "days_ago": 2})
    assert any(k.startswith("bluesky:") for k in evidence.seen)
    first = next(iter(evidence.seen))
    assert "bio" in tools["get_account"].invoke({"post_id": first})
    assert "replies" not in tools["get_replies"].invoke({"post_id": "x:nope"})
    asks = tools["search_posts"].invoke({"term": "ghost prompt", "kind": "questions"})
    assert "mean" in asks


def test_answer_is_checked_and_saved() -> None:
    env = Env()
    agent = PicksFromResults(
        who_uses_it="people like @lazy_agent4 and other web devs",
        other_senses=["a prompt you never send"],
        sources=["https://made-up.example", "https://news.example/not-returned"],
    )
    result = _decode(env, agent)
    assert agent.calls == 3
    assert len(result.example_ids) == 2  # "x:made_up" was never read: dropped
    assert result.sources == []  # no web page was returned for it: none count
    assert "@" not in result.who_uses_it
    saved = db.latest_decoding(env.conn, "ghost prompt")
    assert saved["other_senses"] == ["a prompt you never send"]
    assert len(saved["examples"]) >= 1  # the example posts were stored and can be read back
    linked = env.conn.execute("SELECT COUNT(*) FROM term_posts").fetchone()[0]
    assert linked == 2


def test_handles_of_authors_it_read_are_scrubbed() -> None:
    env = Env()
    result = _decode(env, PicksFromResults(who_uses_it="placeholder"))
    handles = {
        r[0].removesuffix(".bsky.social")
        for r in env.conn.execute("SELECT author_handle FROM posts")
    }
    result2 = _decode(env, PicksFromResults(who_uses_it=f"mostly {sorted(handles)[0]}"))
    assert result.who_uses_it == "placeholder"
    assert sorted(handles)[0] not in result2.who_uses_it


def test_nothing_read_means_no_meaning() -> None:
    env = Env()
    guess = tool_call("Decoding", meaning="guess", usage="u", who_uses_it="", example_ids=[],
                      confidence=0.9, evidence_note="", safety="safe")  # fmt: skip
    agent = ScriptedAgentLLM([guess])
    assert _decode(env, agent) is None
    assert db.latest_decoding(env.conn, "ghost prompt") is None


def test_web_sources_count_when_the_tool_returned_them() -> None:
    real = "https://dictionary.example/rizz"
    agent = PicksFromResults("rizz", sources=[real, "https://fake.example"])
    assert _decode(Env(), agent, "rizz").sources == [real]


def test_an_unsafe_meaning_blocks_the_term() -> None:
    env = Env()
    agent = PicksFromResults(safety="sexual", safety_reason="the meaning is sexual")
    result = _decode(env, agent)
    assert result.safety == "sexual"
    assert db.term_row(env.conn, "ghost prompt") is None  # gone from every public table
    assert db.latest_decoding(env.conn, "ghost prompt") is None
    assert "ghost prompt" in db.blocked_terms(env.conn)  # never proposed again
    row = env.conn.execute("SELECT category, checked_by FROM safety_checks").fetchone()
    assert tuple(row) == ("sexual", "decoder:fake")
