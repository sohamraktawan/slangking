from pathlib import Path

import pytest
from fakes import FakeLLM

from slangking import db
from slangking.safety import filter_candidates, load_blocklist
from slangking.schemas import SafetyOutput, SafetyVerdict
from slangking.scout import Candidate

MODEL = ("anthropic", "fake")


@pytest.fixture
def blocklist(tmp_path: Path):
    path = tmp_path / "blocklist.txt"
    path.write_text("# test list\nbadword\nvery bad phrase\n")
    return load_blocklist(path)


def _cand(term: str, *texts: str) -> Candidate:
    posts = [
        {"platform": "x", "id": str(i), "author_handle": "a", "text": t}
        for i, t in enumerate(texts)
    ]
    return Candidate(term, "why", posts=posts)


def _verdicts(**unsafe: bool):
    return lambda _: SafetyOutput(
        verdicts=[
            SafetyVerdict(term=t, unsafe=u, category="slur" if u else "none", reason="r")
            for t, u in unsafe.items()
        ]
    )


def test_whole_word_matching(blocklist) -> None:
    assert blocklist.search("that is a BADWORD here")
    assert blocklist.search("a very bad phrase indeed")
    assert not blocklist.search("badwords and notbadword are different words")


def test_blocklist_hit_is_blocked_without_asking_the_llm(blocklist) -> None:
    conn = db.connect(":memory:")
    llm = FakeLLM(_verdicts())
    kept, blocked = filter_candidates(conn, llm, MODEL, [_cand("badword", "x")], blocklist)
    assert (kept, blocked) == ([], ["badword"])
    assert llm.prompts == []
    assert db.blocked_terms(conn) == {"badword"}


def test_llm_flags_a_new_coded_term(blocklist) -> None:
    conn = db.connect(":memory:")
    cands = [_cand("context goblin", "i'm a context goblin"), _cand("codeword", "codeword lol")]
    llm = FakeLLM(_verdicts(**{"context goblin": False, "codeword": True}))
    kept, blocked = filter_candidates(conn, llm, MODEL, cands, blocklist)
    assert [c.term for c in kept] == ["context goblin"] and blocked == ["codeword"]
    assert len(llm.prompts) == 1  # one call for all new terms
    rows = conn.execute(
        "SELECT term, unsafe, checked_by FROM safety_checks ORDER BY term"
    ).fetchall()
    assert [tuple(r) for r in rows] == [("codeword", 1, "fake"), ("context goblin", 0, "fake")]


def test_missing_verdict_fails_closed(blocklist) -> None:
    conn = db.connect(":memory:")
    llm = FakeLLM(_verdicts(**{"context goblin": False}))  # says nothing about "evalbaiting"
    kept, blocked = filter_candidates(
        conn, llm, MODEL, [_cand("context goblin", "x"), _cand("evalbaiting", "y")], blocklist
    )
    assert [c.term for c in kept] == ["context goblin"] and blocked == ["evalbaiting"]


def test_failed_llm_call_decides_nothing_today(blocklist) -> None:
    conn = db.connect(":memory:")
    kept, blocked = filter_candidates(
        conn, FakeLLM(lambda _: None), MODEL, [_cand("t", "t")], blocklist
    )
    assert (kept, blocked) == ([], [])
    assert conn.execute("SELECT COUNT(*) FROM safety_checks").fetchone()[0] == 0


def test_unclean_example_posts_are_dropped(blocklist) -> None:
    conn = db.connect(":memory:")
    cand = _cand("context goblin", "context goblin badword", "context goblin vibes")
    [kept], _ = filter_candidates(
        conn, FakeLLM(_verdicts(**{"context goblin": False})), MODEL, [cand], blocklist
    )
    assert [p["text"] for p in kept.posts] == ["context goblin vibes"]


def test_known_terms_are_not_rechecked(blocklist) -> None:
    conn = db.connect(":memory:")
    conn.execute(
        "INSERT INTO terms (term, status, first_seen, last_seen, scout_reason)"
        " VALUES ('context goblin', 'candidate', '2026-11-01', '2026-11-01', 'r')"
    )
    llm = FakeLLM(_verdicts())
    kept, _ = filter_candidates(conn, llm, MODEL, [_cand("context goblin", "x")], blocklist)
    assert len(kept) == 1 and llm.prompts == []
