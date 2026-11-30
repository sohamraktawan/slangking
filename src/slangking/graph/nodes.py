"""Graph nodes. Dependencies (LLM, tools, store, counter) are injected via closures."""

import json
import logging
from collections.abc import Callable
from datetime import date

import httpx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from slangking.detector import Thresholds, assess
from slangking.graph.state import DailyState
from slangking.prompts import DECODE_PROMPT, EXTRACT_PROMPT, SCOUT_SYSTEM
from slangking.schemas import CandidateList, DecodedList, Post, SlangCandidate, TermSignal
from slangking.store import Store
from slangking.tools.x_api import (
    COUNT_WINDOW_DAYS,
    SEARCH_TOOL_NAME,
    VolumeCounter,
    XRateLimitError,
)

log = logging.getLogger(__name__)

LLMFactory = Callable[[], BaseChatModel]


def _as_of(state: DailyState) -> date:
    v = state["as_of"]
    return v if isinstance(v, date) else date.fromisoformat(v)  # Studio sends strings


# --- discovery (agentic) ---


def route_start(state: DailyState) -> str:
    return "scout" if state.get("discover", True) else "measure"


def make_scout_node(get_llm: LLMFactory, tools: list[BaseTool], max_rounds: int) -> Callable:
    """Agent node: decides which X searches to run."""

    def scout(state: DailyState) -> dict:
        focus = state.get("focus")
        system = SystemMessage(
            SCOUT_SYSTEM.format(
                max_rounds=max_rounds, focus=f"\n\nToday's focus: {focus}" if focus else ""
            )
        )
        llm = get_llm().bind_tools(tools)
        return {"messages": [llm.invoke([system, *state["messages"]])]}

    return scout


def make_scout_router(max_rounds: int) -> Callable:
    def route(state: DailyState) -> str:
        last = state["messages"][-1]
        rounds = sum(1 for m in state["messages"] if isinstance(m, AIMessage) and m.tool_calls)
        if isinstance(last, AIMessage) and last.tool_calls and rounds <= max_rounds:
            return "tools"
        return "collect"

    return route


def collect_posts(state: DailyState) -> dict:
    """Gather and de-duplicate posts from every search tool result."""
    seen: dict[str, Post] = {}
    for m in state.get("messages", []):
        if not (isinstance(m, ToolMessage) and m.name == SEARCH_TOOL_NAME):
            continue
        try:
            payload = json.loads(m.content)
        except (TypeError, json.JSONDecodeError):
            continue
        if isinstance(payload, list):
            for raw in payload:
                post = Post.model_validate(raw)
                seen.setdefault(post.id, post)
    return {"posts": list(seen.values())}


def route_after_collect(state: DailyState) -> str:
    return "extract" if state.get("posts") else "measure"


def make_extract_node(get_llm: LLMFactory, store: Store) -> Callable:
    """Find slang in today's posts and keep only terms not already in the store."""

    def extract(state: DailyState) -> dict:
        posts = state["posts"]
        valid_ids = {p.id for p in posts}
        chain = EXTRACT_PROMPT | get_llm().with_structured_output(CandidateList)
        result: CandidateList = chain.invoke(
            {"posts": "\n".join(f"{p.id} | {p.text}" for p in posts)}
        )

        merged: dict[str, set[str]] = {}
        for c in result.candidates:
            ids = {i for i in c.post_ids if i in valid_ids}  # drop hallucinated IDs
            if ids:
                merged.setdefault(c.term.strip().lower(), set()).update(ids)
        known = store.known_terms(list(merged))
        return {
            "candidates": [
                SlangCandidate(term=t, post_ids=sorted(ids))
                for t, ids in merged.items()
                if t not in known
            ]
        }

    return extract


def route_after_extract(state: DailyState) -> str:
    return "decode" if state.get("candidates") else "measure"


def make_decode_node(get_llm: LLMFactory, store: Store) -> Callable:
    """Define each new term and add it to the watchlist."""

    def decode(state: DailyState) -> dict:
        by_id = {p.id: p for p in state["posts"]}
        wanted = {c.term for c in state["candidates"]}
        blocks = []
        for c in state["candidates"]:
            examples = "\n".join(f"  - {by_id[i].text}" for i in c.post_ids[:3])
            blocks.append(f"* {c.term}\n{examples}")
        chain = DECODE_PROMPT | get_llm().with_structured_output(DecodedList)
        result: DecodedList = chain.invoke({"terms": "\n".join(blocks)})

        decoded = [d for d in result.items if d.term.strip().lower() in wanted]
        for d in decoded:
            store.add_term(d, first_seen=_as_of(state))
        return {"decoded": decoded}

    return decode


# --- tracking (deterministic) ---


def make_measure_node(store: Store, counter: VolumeCounter, max_terms: int) -> Callable:
    """Fetch daily X volume for every term on the watchlist."""

    def measure(state: DailyState) -> dict:
        for term in store.watchlist(max_terms):
            try:
                store.upsert_counts(term, counter(term, _as_of(state)))
            except XRateLimitError as e:
                log.warning("Stopping measurement early: %s", e)
                break
            except httpx.HTTPError as e:
                log.warning("Could not measure %r: %s", term, e)
        return {}

    return measure


def make_detect_node(store: Store, th: Thresholds, max_terms: int) -> Callable:
    """Classify each watched term and record flag / mainstream transitions."""

    def detect(state: DailyState) -> dict:
        as_of = _as_of(state)
        watch = store.watchlist(max_terms)
        signals = []
        for term in watch:
            reading = assess(store.series(term, as_of, COUNT_WINDOW_DAYS), th)
            flagged, mainstream = store.apply_reading(term, reading, as_of)
            signals.append(
                TermSignal(
                    term=term,
                    status=reading.status,
                    growth=reading.growth,
                    recent_volume=reading.recent_volume,
                    newly_flagged=flagged,
                    newly_mainstream=mainstream,
                )
            )
        store.record_run(
            as_of,
            posts_seen=len(state.get("posts", [])),
            new_terms=len(state.get("decoded", [])),
            measured=len(watch),
            flagged=sum(s.newly_flagged for s in signals),
        )
        signals.sort(key=lambda s: s.growth, reverse=True)
        return {"signals": signals}

    return detect
