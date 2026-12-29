"""External lookups for the agents: web pages that explain a term, Wikipedia/Wikidata
entries, arXiv papers. Each has a mock version (plain code, free) and a live one.
LOOKUPS=mock|live picks them; results are cached in `lookup_cache`, so when the Investigator
and later the Decoder ask the same thing, only the first call costs anything.

Live web search: the basic web_search_20250305 tool (the dynamic-filtering version once cited
a URL "from memory"), crawler-accessible domains only, and only URLs that really came back
from the search count.
"""

import html
import json
import re
import sqlite3
import threading
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import httpx
from langchain_core.language_models import BaseChatModel

from slangking import db
from slangking.prompts import WEB_SEARCH_PROMPT
from slangking.schemas import WebPage, WebPages
from slangking.sources.mock import MOCK_ENTITIES, mock_arxiv, mock_trends, mock_web_pages

WEB_SEARCH_TOOL = "web_search_20250305"
USER_AGENT = "SlangKing/0.1 (slang research project)"  # Wikimedia asks for a UA; no personal data
HTTP_TIMEOUT = 15.0


@dataclass
class Usage:
    """What one lookup cost: API calls, paid web searches, LLM tokens."""

    api_calls: int = 0
    searches: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class WebResult:
    pages: list[WebPage]  # only pages that really came back from the search
    note: str  # what was searched
    usage: Usage = field(default_factory=Usage)


# --- web: pages that explain the term ----------------------------------------------------


class MockWeb:
    """Mock pages from sources/mock.py. Plain code: no LLM call."""

    def search(self, term: str, day: date) -> WebResult:
        pages = [
            WebPage(url=p["url"], title=p["title"], says=p["text"], date=p["date"])
            for p in mock_web_pages(term, day)
        ]
        return WebResult(pages, f'mock web search for "{term}"', Usage(api_calls=1))


class LiveWeb:
    """One Claude call with Anthropic's server-side web search (~$0.01 per search)."""

    def __init__(self, llm: BaseChatModel, domains: list[str], max_searches: int):
        self.llm, self.domains, self.max_searches = llm, domains, max_searches

    def search(self, term: str, day: date) -> WebResult:
        tool = {
            "type": WEB_SEARCH_TOOL,
            "name": "web_search",
            "max_uses": self.max_searches,
            "allowed_domains": self.domains,
        }
        msg = self.llm.bind_tools([tool]).invoke(
            [("system", WEB_SEARCH_PROMPT), ("human", f'Term: "{term}"\nToday: {day}')]
        )
        usage = msg.usage_metadata or {}
        searches = (msg.response_metadata.get("usage") or {}).get("server_tool_use") or {}
        seen = result_urls(msg.content)
        pages = [p for p in parse_pages(msg.text) if p.url in seen]
        return WebResult(
            pages,
            f'web search for "{term}" on {len(self.domains)} credible domains: {len(seen)} results',
            Usage(
                1,
                searches.get("web_search_requests", 0),
                usage.get("input_tokens", 0),
                usage.get("output_tokens", 0),
            ),  # fmt: skip
        )


def result_urls(content: list) -> set[str]:
    """URLs that really came back from web search (not ones the model typed itself)."""
    urls = set()
    for block in content:
        if isinstance(block, dict) and block.get("type") == "web_search_tool_result":
            results = block.get("content")
            if isinstance(results, list):  # on errors this is a single error object
                urls |= {r["url"] for r in results if isinstance(r, dict) and "url" in r}
    return urls


def parse_pages(text: str) -> list[WebPage]:
    """The model's JSON answer; anything unreadable counts as no pages."""
    match = re.search(r"\{.*\}", text, re.S)
    try:
        return WebPages.model_validate(json.loads(match.group(0))).pages
    except (AttributeError, ValueError):
        return []


# --- entity: is it a product, company, person or model name? ---------------------------------


class MockEntities:
    def lookup(self, term: str) -> tuple[list[dict], Usage]:
        return MOCK_ENTITIES.get(term, []), Usage(api_calls=1)


class LiveEntities:
    """Wikipedia search + Wikidata entity search (both free)."""

    def lookup(self, term: str) -> tuple[list[dict], Usage]:
        headers = {"User-Agent": USER_AGENT}
        with httpx.Client(headers=headers, timeout=HTTP_TIMEOUT) as http:
            wd = http.get(
                "https://www.wikidata.org/w/api.php",
                params={
                    "action": "wbsearchentities",
                    "search": term,
                    "language": "en",
                    "format": "json",
                    "limit": 3,
                },  # fmt: skip
            ).json()
            wp = http.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": term,
                    "srlimit": 3,
                    "format": "json",
                },  # fmt: skip
            ).json()
        found = [
            {"label": e.get("label", ""), "description": e.get("description", ""),
             "url": f"https://www.wikidata.org/wiki/{e['id']}"}
            for e in wd.get("search", [])
        ]  # fmt: skip
        found += [
            {"label": r["title"],
             "description": html.unescape(re.sub(r"<[^>]+>", "", r.get("snippet", ""))),
             "url": "https://en.wikipedia.org/wiki/" + r["title"].replace(" ", "_")}
            for r in wp.get("query", {}).get("search", [])
        ]  # fmt: skip
        return found, Usage(api_calls=2)


# --- arxiv: does it appear in AI papers? ------------------------------------------------------


class MockArxiv:
    def search(self, term: str) -> tuple[dict, Usage]:
        return mock_arxiv(term), Usage(api_calls=1)


class LiveArxiv:
    """arXiv API: exact phrase in title or abstract. arXiv asks for ~3 s between calls."""

    _lock = threading.Lock()
    _last = 0.0

    def search(self, term: str) -> tuple[dict, Usage]:
        phrase = term.replace('"', "")
        query = f'ti:"{phrase}" OR abs:"{phrase}"'
        with LiveArxiv._lock:
            wait = 3.0 - (time.monotonic() - LiveArxiv._last)
            if wait > 0:
                time.sleep(wait)
            resp = httpx.get(
                "https://export.arxiv.org/api/query",
                params={"search_query": query, "max_results": 5},
                headers={"User-Agent": USER_AGENT},
                timeout=HTTP_TIMEOUT,
            )
            LiveArxiv._last = time.monotonic()
        ns = {"a": "http://www.w3.org/2005/Atom", "os": "http://a9.com/-/spec/opensearch/1.1/"}
        root = ET.fromstring(resp.text)
        total = int(root.findtext("os:totalResults", "0", ns))
        papers = [
            {"id": e.findtext("a:id", "", ns).rsplit("/", 1)[-1],
             "title": " ".join(e.findtext("a:title", "", ns).split())}
            for e in root.findall("a:entry", ns)
        ]  # fmt: skip
        return {"total": total, "papers": papers}, Usage(api_calls=1)


# --- Google Trends: how much people search for it -----------------------------------------


class MockTrends:
    def score(self, term: str, day: date) -> tuple[int | None, str]:
        return mock_trends(term, day), "mock search interest, 0-100"


class LiveTrends:
    """No official Google Trends API exists; a provider is chosen later. Until then the
    agent is told the score is not available and can use web_search instead."""

    def score(self, term: str, day: date) -> tuple[int | None, str]:
        return None, "no Google Trends provider configured yet"


# --- the facade the agents use (with the cache) ----------------------------------------------


class Lookups:
    """All lookups in one place, cached in `lookup_cache` for `cache_days`."""

    def __init__(self, conn, web, entities, arxiv, cache_days: int, db_lock: threading.Lock,
                 trends=None, web_searches_per_term: int = 3):  # fmt: skip
        self.conn, self.web_client, self.entities, self.arxiv_client = conn, web, entities, arxiv
        self.cache_days, self.db_lock = cache_days, db_lock
        self.web_searches_per_term = web_searches_per_term
        self.trends_client = trends or LiveTrends()

    def web(self, term: str, day: date) -> WebResult:
        def fetch():
            r = self.web_client.search(term, day)
            return {"pages": [p.model_dump() for p in r.pages], "note": r.note}, r.usage

        data, usage = self._cached("web", term, day, fetch)
        return WebResult([WebPage(**p) for p in data["pages"]], data["note"], usage)

    def capped_web(self, term: str, query: str, day: date, agent: str) -> WebResult | None:
        """The agents' web search: `query` while working on `term`. A cache hit is free.
        Paid searches are capped per term and day, for all agents together (a cost cap,
        not a decision rule). Over the cap: None, and the request is logged for review."""
        with self.db_lock:
            hit = db.cached_lookup(self.conn, "web", query, day, self.cache_days)
            if hit is not None:
                db.log_web_search(self.conn, term, day, agent, query, "cached")
                return WebResult([WebPage(**p) for p in hit["pages"]], hit["note"], Usage())
            if db.paid_web_searches(self.conn, term, day) >= self.web_searches_per_term:
                db.log_web_search(self.conn, term, day, agent, query, "refused")
                return None
            # Counted before the call, in the same lock: two parallel calls can't both
            # take the last search.
            db.log_web_search(self.conn, term, day, agent, query, "paid")
        r = self.web_client.search(query, day)  # network call: outside the lock
        result = {"pages": [p.model_dump() for p in r.pages], "note": r.note}
        with self.db_lock:
            db.save_lookup(self.conn, "web", query, day, result)
        return r

    def entity(self, term: str, day: date) -> tuple[list[dict], Usage]:
        return self._cached("entity", term, day, lambda: self.entities.lookup(term))

    def arxiv(self, term: str, day: date) -> tuple[dict, Usage]:
        return self._cached("arxiv", term, day, lambda: self.arxiv_client.search(term))

    def trends(self, term: str, day: date) -> tuple[int | None, str]:
        """Search interest 0-100 on `day`, or None if not available. Not cached: it is free
        (mock) or not available (live)."""
        return self.trends_client.score(term, day)

    def _cached(self, kind: str, query: str, day: date, fetch: Callable):
        with self.db_lock:
            hit = db.cached_lookup(self.conn, kind, query, day, self.cache_days)
        if hit is not None:
            return hit, Usage()  # cached: free
        result, usage = fetch()  # network call: outside the lock, so tools can run in parallel
        with self.db_lock:
            db.save_lookup(self.conn, kind, query, day, result)
        return result, usage


def make_lookups(
    conn: sqlite3.Connection,
    mode: str,
    web_llm: BaseChatModel | None,  # only for live web search
    web_domains: list[str],
    max_searches: int,
    cache_days: int,
    db_lock: threading.Lock,
    web_searches_per_term: int = 3,
) -> Lookups:
    if mode == "mock":
        return Lookups(conn, MockWeb(), MockEntities(), MockArxiv(), cache_days, db_lock,
                       MockTrends(), web_searches_per_term)  # fmt: skip
    live_web = LiveWeb(web_llm, web_domains, max_searches)
    return Lookups(conn, live_web, LiveEntities(), LiveArxiv(), cache_days, db_lock,
                   web_searches_per_term=web_searches_per_term)  # fmt: skip


def load_domains(path: Path) -> list[str]:
    lines = [line.strip() for line in path.read_text().splitlines()]
    return [line for line in lines if line and not line.startswith("#")]
