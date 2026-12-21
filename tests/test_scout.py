import re
from datetime import date

from fakes import FakeLLM, scout_checklist, scout_output

from slangking import db
from slangking.scout import group_by_text, normalize, run_scout

DAY = date(2026, 11, 15)
MODEL = ("anthropic", "fake")


def _post(i: int, text: str, author: str = "a") -> dict:
    return {"platform": "x", "id": str(i), "author_handle": author, "text": text}


def _conn_with(posts: list[dict]):
    conn = db.connect(":memory:")
    for p in posts:
        conn.execute(
            "INSERT INTO posts VALUES (?, ?, 'id', ?, '2020-01-01', ?, '2026-11-15', ?, 'c', 'q')",
            (p["platform"], p["id"], p["author_handle"], p["text"], DAY.isoformat()),
        )
    return conn


CHECKLIST = scout_checklist()


def scout(conn, llm, *args, **kwargs):
    """run_scout with the real Scout checklist."""
    return run_scout(conn, llm, MODEL, DAY, *args, checklist=CHECKLIST, **kwargs)


def _finds(*terms: str, verdict: str = "candidate"):
    """Fake Scout: cites every numbered post that contains one of `terms`."""

    def answer(prompt: str):
        lines = re.findall(r"^\[(\d+)\] (.*)$", prompt, re.M)
        found = []
        for term in terms:
            nums = [int(n) for n, text in lines if term in text.lower()]
            if nums:
                found.append((term.title(), nums))
        return scout_output(found, verdict=verdict)

    return answer


def test_normalize() -> None:
    assert normalize('  "Context  Goblin" ') == "context goblin"
    assert normalize("$GPTCOIN") == "gptcoin"


def test_identical_texts_are_sent_once_but_all_posts_count() -> None:
    posts = [_post(i, "gptcoin to the moon", author=f"bot{i}") for i in range(5)]
    conn = _conn_with(posts + [_post(9, "evals are the real moat")])
    llm = FakeLLM(_finds("gptcoin"))
    [c] = scout(conn, llm, batch_size=150, max_candidates=30)
    assert llm.prompts[0].count("gptcoin to the moon") == 1  # sent once
    assert c.term == "gptcoin" and c.authors == 5  # but all 5 bot posts are linked
    assert len(group_by_text(posts)) == 1


def test_posts_are_batched() -> None:
    conn = _conn_with([_post(i, f"post number {i}") for i in range(7)])
    llm = FakeLLM(lambda _: scout_output([]))
    scout(conn, llm, batch_size=3, max_candidates=30)
    assert len(llm.prompts) == 3  # 3 + 3 + 1
    assert conn.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0] == 3


def test_hallucinated_term_is_dropped() -> None:
    conn = _conn_with([_post(1, "evals are the real moat")])
    made_up = scout_output([("vibe fork", [1])])
    assert scout(conn, FakeLLM(lambda _: made_up), 150, 30) == []


def test_out_of_range_post_numbers_are_ignored() -> None:
    conn = _conn_with([_post(1, "a true context goblin")])
    answer = scout_output([("context goblin", [0, 1, 99])])
    [c] = scout(conn, FakeLLM(lambda _: answer), 150, 30)
    assert len(c.posts) == 1


def test_skip_and_cap() -> None:
    posts = [_post(1, "context goblin", "a"), _post(2, "context goblin again", "b")]
    posts += [_post(3, "evalbaiting", "a"), _post(4, "rizz", "a")]
    conn = _conn_with(posts)
    llm = FakeLLM(_finds("context goblin", "evalbaiting", "rizz"))
    found = scout(conn, llm, 150, max_candidates=1, skip={"rizz"})
    assert [c.term for c in found] == ["context goblin"]  # most authors wins the 1 slot


def test_unparseable_answer_skips_the_batch() -> None:
    conn = _conn_with([_post(1, "context goblin")])
    assert scout(conn, FakeLLM(lambda _: None), 150, 30) == []


def test_same_term() -> None:
    from slangking.scout import same_term

    assert same_term("tensored", "absolutely tensored")
    assert same_term("agent drip", "drip")
    assert not same_term("drip", "dripping")  # whole words only
    assert not same_term("context goblin", "evalbaiting")


def test_known_name_wins_over_a_variant() -> None:
    conn = _conn_with([_post(1, "absolutely tensored again", "tess")])
    llm = FakeLLM(_finds("tensored"))
    [c] = scout(conn, llm, 150, 30, known={"absolutely tensored"})
    assert c.term == "absolutely tensored"


def test_variants_on_one_day_merge_under_the_longer_name() -> None:
    posts = [_post(1, "all agent drip no substance", "a"), _post(2, "pure drip lol", "b")]
    conn = _conn_with(posts)
    llm = FakeLLM(_finds("drip", "agent drip"))
    [c] = scout(conn, llm, 150, 30)
    assert c.term == "agent drip" and c.authors == 1  # counts posts containing its own name


def test_reason_counts_come_from_code_not_the_llm() -> None:
    posts = [
        _post(1, "big context goblin energy", "a"),
        _post(2, "what does context goblin mean", "b"),
        _post(3, "context goblins everywhere", "c"),  # not cited by the LLM, still counted
        _post(4, "evals are the real moat", "a"),
    ]
    conn = _conn_with(posts)
    answer = scout_output([("context goblin", [1])], reason="new compound word")
    [c] = scout(conn, FakeLLM(lambda _: answer), 150, 30)
    assert c.reason == (
        "seen in 3 posts by 3 accounts today, 1 asking what it means. new compound word"
    )


def test_matching_is_by_whole_word_start() -> None:
    conn = _conn_with([_post(1, "LGTM, merging", "a"), _post(2, "Quillmesh is neat", "b"),
                       _post(3, "someone said hi", "c")])  # fmt: skip
    found = scout(conn, FakeLLM(_finds("lgtm", "quillmesh", "moe")), 150, 30)
    assert {c.term for c in found} == {"lgtm", "quillmesh"}  # "moe" isn't in "someone"


def test_every_checklist_answer_is_logged_but_only_candidates_go_on() -> None:
    conn = _conn_with([_post(1, "context goblin", "a"), _post(2, "rizz", "b")])
    llm = FakeLLM(_finds("rizz", verdict="not_candidate"))
    assert scout(conn, llm, 150, 30) == []
    [run] = db.checklist_runs(conn, "scout")
    assert run["term"] == "rizz" and run["verdict"] == "not_candidate"
    assert run["checklist_version"] == "scout_v1" and run["knobs_version"] == "knobs_v2"
    assert run["knobs"] == {"novelty_min": 5, "min_posts": 3, "min_accounts": 2}
    assert run["signals"]["post_count"] == 1 and run["signals"]["novelty_ratio"] is None
    assert run["answers"]["novelty"] == "yes" and run["answers"]["novelty_evidence"] == "test"


def test_the_prompt_has_the_checklist_and_the_phrase_table() -> None:
    conn = _conn_with([_post(1, "my context goblin era", "a")])
    llm = FakeLLM(lambda _: scout_output([]))
    scout(conn, llm, 150, 30)
    assert "context goblin: novelty no history, 1 posts, 1 accounts" in llm.prompts[0]


def test_each_batch_is_traced() -> None:
    conn = _conn_with([_post(1, "context goblin", "a"), _post(2, "rizz", "b")])
    scout(conn, FakeLLM(_finds("rizz", verdict="not_candidate")), 1, 30)  # 2 batches
    rows = db.traces(conn)
    assert {r["run_id"] for r in rows} == {f"scout:{DAY}:1", f"scout:{DAY}:2"}
    first = [r for r in rows if r["run_id"] == f"scout:{DAY}:1"]
    assert [r["kind"] for r in first] == ["system", "prompt", "answer"]
    assert "PHRASE TABLE" in first[1]["content"]
