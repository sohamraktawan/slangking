from datetime import date

from slangking import db
from slangking.mainstream import (
    MainstreamResult,
    MockMainstream,
    checked_lookup,
    parse_answer,
    result_urls,
)

DAY = date(2026, 11, 15)


def test_mock_checker() -> None:
    m = MockMainstream()
    assert m.lookup("rizz", DAY)[0].mainstream
    assert m.lookup("lgtm", DAY)[0].mainstream
    assert not m.lookup("absolutely tensored", DAY)[0].mainstream
    # context goblin starts Nov 1 and "gets an explainer" on Nov 23
    assert not m.lookup("context goblin", date(2026, 11, 22))[0].mainstream
    later = m.lookup("context goblin", date(2026, 11, 23))[0]
    assert later.mainstream and later.earliest_date == "2026-11-23"


def test_only_real_search_results_count_as_sources() -> None:
    content = [
        {"type": "text", "text": "..."},
        {
            "type": "web_search_tool_result",
            "content": [{"type": "web_search_result", "url": "https://www.dictionary.com/rizz"}],
        },
        {"type": "web_search_tool_result", "content": {"type": "error", "error_code": "x"}},
    ]
    seen = result_urls(content)
    assert seen == {"https://www.dictionary.com/rizz"}
    answer = (
        'Sure! {"mainstream": true, "earliest_date": "2023-12-04", "summary": "in dictionaries",'
        ' "sources": ["https://www.dictionary.com/rizz", "https://made-up.example/rizz"]}'
    )
    r = parse_answer(answer, seen)
    assert r.mainstream and r.sources == ["https://www.dictionary.com/rizz"]


def test_mainstream_claim_without_real_source_is_downgraded() -> None:
    answer = '{"mainstream": true, "sources": ["https://from-memory.example"], "summary": "x"}'
    r = parse_answer(answer, seen_urls=set())
    assert not r.mainstream and "no search result backs it" in r.summary


def test_unreadable_answer_is_not_mainstream() -> None:
    assert not parse_answer("I think so, yes!", set()).mainstream
    assert not parse_answer('{"mainstream": "maybe"}', set()).mainstream


class CountingChecker:
    name = "counting"

    def __init__(self):
        self.calls = 0

    def lookup(self, term, day):
        self.calls += 1
        return MainstreamResult(mainstream=False, summary="nothing"), 1


def test_lookups_are_cached_for_cache_days() -> None:
    conn = db.connect(":memory:")
    checker = CountingChecker()
    checked_lookup(conn, checker, "context goblin", date(2026, 11, 10), cache_days=7)
    checked_lookup(conn, checker, "context goblin", date(2026, 11, 17), cache_days=7)
    assert checker.calls == 1  # 7 days later: still cached
    checked_lookup(conn, checker, "context goblin", date(2026, 11, 18), cache_days=7)
    assert checker.calls == 2  # 8 days later: looked up again
    searches = conn.execute("SELECT SUM(searches) FROM mainstream_checks").fetchone()[0]
    assert searches == 2
