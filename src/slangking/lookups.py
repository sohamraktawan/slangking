"""External lookups for the Verifier: web explainer pages, Wikipedia/Wikidata entities,
arXiv papers. Each has a mock version (deterministic, free) and a live one.
VERIFIER_LOOKUPS=mock|live picks them; results are cached in `lookup_cache`.

Web search reuses what we measured in Stage 5 part 1: the basic web_search_20250305 tool
(the dynamic-filtering version once cited a URL "from memory"), crawler-accessible domains
only, and only URLs that really came back from the search count.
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
from slangking.llm import ask_structured
from slangking.prompts import PAGE_JUDGE_PROMPT, WEB_SEARCH_PROMPT
from slangking.schemas import PageJudgement, PageJudgements
from slangking.sources.mock import MOCK_ENTITIES, mock_arxiv, mock_web_pages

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
    pages: list[PageJudgement]  # only pages that really came back from the search
    query_note: str  # what was searched, for evidence when nothing was found
    usage: Usage = field(default_factory=Usage)


# --- web: explainer pages for THIS meaning ---------------------------------------------------


class MockWeb:
    """Mock pages, judged by a real (cheap) LLM call: does each page match the meaning?"""

    def __init__(self, judge_llm: BaseChatModel):
        self.judge_llm = judge_llm

    def search(self, term: str, meaning: str, day: date) -> WebResult:
        pages = mock_web_pages(term, day)
        if not pages:
            return WebResult([], f'mock web search for "{term}": 0 results', Usage(api_calls=1))
        listing = "\n".join(
            f"- {p['url']} | {p['title']} | {p['date']} | {p['text']}" for p in pages
        )
        prompt = f'Term: "{term}"\nClaimed meaning: {meaning}\n\nPages:\n{listing}'
        reply = ask_structured(self.judge_llm, PageJudgements, PAGE_JUDGE_PROMPT, prompt)
        judged = reply.parsed.pages if reply.parsed else []
        real = {p["url"] for p in pages}
        usage = Usage(1, 0, reply.input_tokens, reply.output_tokens)
        return WebResult([j for j in judged if j.url in real], f"{len(pages)} pages", usage)


class LiveWeb:
    """One Claude call with Anthropic's server-side web search, judging each page."""

    def __init__(self, llm: BaseChatModel, domains: list[str], max_searches: int):
        self.llm, self.domains, self.max_searches = llm, domains, max_searches

    def search(self, term: str, meaning: str, day: date) -> WebResult:
        tool = {
            "type": WEB_SEARCH_TOOL,
            "name": "web_search",
            "max_uses": self.max_searches,
            "allowed_domains": self.domains,
        }
        msg = self.llm.bind_tools([tool]).invoke(
            [
                ("system", WEB_SEARCH_PROMPT),
                ("human", f'Term: "{term}"\nClaimed meaning: {meaning}\nToday: {day}'),
            ]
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


def parse_pages(text: str) -> list[PageJudgement]:
    """The model's JSON answer; anything unreadable counts as no pages."""
    match = re.search(r"\{.*\}", text, re.S)
    try:
        return PageJudgements.model_validate(json.loads(match.group(0))).pages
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


# --- the facade the Verifier uses (with the cache) -------------------------------------------


class Lookups:
    """All lookups in one place, cached in `lookup_cache` for `cache_days`."""

    def __init__(self, conn, web, entities, arxiv, cache_days: int, db_lock: threading.Lock):
        self.conn, self.web_client, self.entities, self.arxiv_client = conn, web, entities, arxiv
        self.cache_days, self.db_lock = cache_days, db_lock

    def web(self, term: str, meaning: str, day: date) -> WebResult:
        def fetch():
            r = self.web_client.search(term, meaning, day)
            return {"pages": [p.model_dump() for p in r.pages], "note": r.query_note}, r.usage

        data, usage = self._cached("web", f"{term}|{meaning}", day, fetch)
        pages = [PageJudgement(**p) for p in data["pages"]]
        return WebResult(pages, data["note"], usage)

    def entity(self, term: str, day: date) -> tuple[list[dict], Usage]:
        return self._cached("entity", term, day, lambda: self.entities.lookup(term))

    def arxiv(self, term: str, day: date) -> tuple[dict, Usage]:
        return self._cached("arxiv", term, day, lambda: self.arxiv_client.search(term))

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
    judge_llm: BaseChatModel,
    web_domains: list[str],
    max_searches: int,
    cache_days: int,
    db_lock: threading.Lock,
) -> Lookups:
    if mode == "mock":
        return Lookups(conn, MockWeb(judge_llm), MockEntities(), MockArxiv(), cache_days, db_lock)
    live_web = LiveWeb(judge_llm, web_domains, max_searches)
    return Lookups(conn, live_web, LiveEntities(), LiveArxiv(), cache_days, db_lock)


def load_domains(path: Path) -> list[str]:
    lines = [line.strip() for line in path.read_text().splitlines()]
    return [line for line in lines if line and not line.startswith("#")]
