import re

from slangking.verifier_checks import account_concentration, moderation_check

BLOCK = re.compile(r"(?<!\w)badword(?!\w)", re.I)


def _posts(counts: dict[str, int], text: str = "yapflation is real") -> list[dict]:
    posts, i = [], 0
    for author, n in counts.items():
        for _ in range(n):
            i += 1
            posts.append({"platform": "x", "id": str(i), "author_handle": author, "text": text})
    return posts


def test_moderation_checks_term_meaning_and_examples() -> None:
    ok = moderation_check("yapflation", "wordy models", ["fine post"], BLOCK)
    assert ok.effect == "ok" and ok.evidence
    bad = moderation_check("yapflation", "a badword thing", ["fine", "also badword"], BLOCK)
    assert bad.effect == "fatal" and bad.measured == 2
    assert bad.evidence == [
        "word-list match in claimed meaning",
        "word-list match in example post 2",
    ]
    assert "badword" not in " ".join(bad.evidence)  # never repeat the word itself


def test_concentration_threshold_is_exclusive() -> None:
    # 100 posts; top 3 accounts wrote 61 -> fatal; 59 -> ok
    over = _posts({"a": 21, "b": 20, "c": 20} | {f"x{i}": 1 for i in range(39)})
    under = _posts({"a": 20, "b": 20, "c": 19} | {f"x{i}": 1 for i in range(41)})
    assert account_concentration(over, 0.60).effect == "fatal"
    assert account_concentration(under, 0.60).effect == "ok"
    assert account_concentration(under, 0.60).measured == 0.59


def test_concentration_ignores_question_posts_and_hides_handles() -> None:
    posts = _posts({"tess": 9}) + _posts({f"q{i}": 1 for i in range(50)}, "what does it mean?")
    check = account_concentration(posts, 0.60)
    assert check.measured == 1.0 and check.effect == "fatal"  # 9 uses, all by tess
    assert "tess" not in " ".join(check.evidence)


def test_concentration_leaves_out_our_curated_timelines() -> None:
    curated = [p | {"query": "@mock_ai_memes"} for p in _posts({"mock_ai_memes": 50})]
    searched = [p | {"query": "LLM lang:en"} for p in _posts({f"s{i}": 1 for i in range(10)})]
    check = account_concentration(curated + searched, 0.60)
    assert check.measured == 0.3 and check.effect == "ok"  # top 3 of 10 searched posts
    assert "50 posts from curated timelines not counted" in check.evidence[0]
