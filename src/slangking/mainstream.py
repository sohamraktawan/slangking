"""Is a term already mainstream? One interface, two checkers.

- MockMainstream: free and deterministic, for mock runs.
- WebMainstream:  a credible source. One Claude call with Anthropic's server-side web
  search tool, limited to dictionary and news domains. This is the only Anthropic-specific
  code on the Skeptic's path; the Skeptic just calls check_mainstream and stays
  model-agnostic.

Costs: web search is $10 per 1,000 searches plus result tokens (~17K input tokens per
lookup in our test), so lookups are cached (see checked_lookup) and capped per call.
"""

import json
import re
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Protocol

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, ValidationError

from slangking import db
from slangking.prompts import MAINSTREAM_PROMPT
from slangking.sources.mock import DECOYS, KNOWN_WORDS, PLANTED_BY_TERM

# The basic web search tool. In our test the dynamic-filtering version (web_search_20260209)
# answered with a URL it said came "from memory"; this one cited real search results.
WEB_SEARCH_TOOL = "web_search_20250305"


class MainstreamResult(BaseModel):
    mainstream: bool
    earliest_date: str | None = None  # earliest dictionary entry / explainer found
    sources: list[str] = []  # URLs that back the answer
    summary: str = ""


class MainstreamChecker(Protocol):
    name: str

    def lookup(self, term: str, day: date) -> tuple[MainstreamResult, int]:
        """(result, paid web searches used)."""
        ...


class MockMainstream:
    """Rizz and the established acronyms are mainstream; planted terms become mainstream
    on their mainstream_on() date; everything else is not."""

    name = "mock"
    _known = {"rizz", *(w.lower() for w in KNOWN_WORDS)}

    def lookup(self, term: str, day: date) -> tuple[MainstreamResult, int]:
        planted = PLANTED_BY_TERM.get(term)
        if planted and planted.mainstream_on() and day >= planted.mainstream_on():
            result = MainstreamResult(
                mainstream=True,
                earliest_date=planted.mainstream_on().isoformat(),
                sources=[f"https://example.com/explainer/{term.replace(' ', '-')}"],
                summary=f"A news explainer for '{term}' appeared.",
            )
        elif term in self._known:
            result = MainstreamResult(
                mainstream=True,
                sources=["https://example.com/dictionary"],
                summary=f"'{term}' has a dictionary entry.",
            )
        else:
            note = " (mock decoy)" if term in DECOYS else ""
            result = MainstreamResult(
                mainstream=False, summary=f"No entry or explainer found{note}."
            )
        return result, 0  # mock lookups use no paid searches


class WebMainstream:
    def __init__(
        self,
        conn: sqlite3.Connection,
        llm: BaseChatModel,
        model: tuple[str, str],  # (provider, model name) for the usage log
        domains: list[str],
        max_searches: int,
    ):
        self.conn, self.llm, self.model = conn, llm, model
        self.domains, self.max_searches = list(domains), max_searches
        self.name = model[1]

    def lookup(self, term: str, day: date) -> tuple[MainstreamResult, int]:
        tool = {
            "type": WEB_SEARCH_TOOL,
            "name": "web_search",
            "max_uses": self.max_searches,
            "allowed_domains": self.domains,
        }
        start = datetime.now(UTC)
        msg = self.llm.bind_tools([tool]).invoke(
            [("system", MAINSTREAM_PROMPT), ("human", f'Term: "{term}". Today is {day}.')]
        )
        usage = msg.usage_metadata or {}
        searches = (msg.response_metadata.get("usage") or {}).get("server_tool_use") or {}
        db.log_llm_call(
            self.conn,
            provider=self.model[0],
            model=self.model[1],
            purpose="mainstream",
            latency_ms=round((datetime.now(UTC) - start).total_seconds() * 1000),
            created_at=datetime.now(UTC).isoformat(),
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
        )
        return parse_answer(msg.text, result_urls(msg.content)), searches.get(
            "web_search_requests", 0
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


def parse_answer(text: str, seen_urls: set[str]) -> MainstreamResult:
    """Parse the model's JSON answer, keeping only sources that were real search results.

    Never trust the LLM where code can check: "mainstream" without at least one real
    source is downgraded to "not shown to be mainstream". A broken answer = not mainstream.
    """
    match = re.search(r"\{.*\}", text, re.S)
    try:
        result = MainstreamResult.model_validate(json.loads(match.group(0)))
    except (AttributeError, json.JSONDecodeError, ValidationError):
        return MainstreamResult(mainstream=False, summary="Could not read the lookup answer.")
    result.sources = [u for u in result.sources if u in seen_urls]
    if result.mainstream and not result.sources:
        result.mainstream = False
        result.summary += " (Claimed mainstream, but no search result backs it.)"
    return result


def checked_lookup(
    conn: sqlite3.Connection, checker: MainstreamChecker, term: str, day: date, cache_days: int
) -> MainstreamResult:
    """Lookup with a cache: reuse a recent answer instead of paying for a new search."""
    cached = db.recent_mainstream_check(conn, term, day, cache_days)
    if cached:
        return MainstreamResult(
            mainstream=bool(cached["mainstream"]),
            earliest_date=cached["earliest_date"],
            sources=cached["sources"],
            summary=cached["summary"],
        )
    result, searches = checker.lookup(term, day)
    db.save_mainstream_check(
        conn,
        term=term,
        day=day,
        searches=searches,
        checked_by=checker.name,
        created_at=datetime.now(UTC).isoformat(),
        **result.model_dump(),
    )
    return result


def load_domains(path: Path) -> list[str]:
    lines = [line.strip() for line in path.read_text().splitlines()]
    return [line for line in lines if line and not line.startswith("#")]
