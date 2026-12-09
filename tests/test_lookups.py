import threading
from datetime import date

from slangking import db
from slangking.lookups import (
    Lookups,
    MockArxiv,
    MockEntities,
    MockWeb,
    Usage,
    parse_pages,
    result_urls,
)

DAY = date(2026, 11, 15)


def test_only_real_search_results_count() -> None:
    content = [
        {"type": "text", "text": "..."},
        {"type": "web_search_tool_result",
         "content": [{"type": "web_search_result", "url": "https://dictionary.example/rizz"}]},
        {"type": "web_search_tool_result", "content": {"type": "error", "error_code": "x"}},
    ]  # fmt: skip
    assert result_urls(content) == {"https://dictionary.example/rizz"}


def test_parse_pages() -> None:
    text = 'Here: {"pages": [{"url": "https://a.example", "says": "charm", "date": null}]}'
    [page] = parse_pages(text)
    assert page.url == "https://a.example" and page.says == "charm"
    assert parse_pages("no json here") == []
    assert parse_pages('{"pages": "broken"}') == []


def test_mock_web_only_shows_pages_that_exist_on_that_day() -> None:
    web = MockWeb()  # plain code: no LLM
    assert web.search("context goblin", date(2026, 11, 22)).pages == []
    later = web.search("context goblin", date(2026, 11, 23)).pages
    assert {p.url for p in later} >= {"https://news.example/context-goblin"}
    assert "charisma" in web.search("rizz", DAY).pages[0].says


def test_mock_entities_and_arxiv() -> None:
    assert MockEntities().lookup("orca-9")[0][0]["label"] == "Orca-9"
    assert MockEntities().lookup("context goblin")[0] == []
    assert MockArxiv().search("sparse grafting")[0]["total"] == 40


class CountingEntities:
    def __init__(self):
        self.calls = 0

    def lookup(self, term):
        self.calls += 1
        return [], Usage(api_calls=1)


def test_lookups_are_cached() -> None:
    conn = db.connect(":memory:")
    entities = CountingEntities()
    lookups = Lookups(conn, None, entities, None, cache_days=7, db_lock=threading.Lock())
    lookups.entity("yapflation", date(2026, 11, 10))
    _, usage = lookups.entity("yapflation", date(2026, 11, 17))
    assert entities.calls == 1 and usage.api_calls == 0  # cached: free
    lookups.entity("yapflation", date(2026, 11, 18))
    assert entities.calls == 2  # 8 days later: looked up again
