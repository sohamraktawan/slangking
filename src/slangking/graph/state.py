"""LangGraph state for one daily SlangKing run."""

from datetime import date
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from slangking.schemas import DecodedSlang, Post, SlangCandidate, TermSignal


class DailyState(TypedDict, total=False):
    as_of: date  # the run date; volumes are measured for complete days before it
    discover: bool  # False = skip the agent, only re-measure the watchlist
    focus: str | None  # optional steer for the scout, e.g. "gaming"

    messages: Annotated[list[AnyMessage], add_messages]  # scout agent conversation
    posts: list[Post]
    candidates: list[SlangCandidate]
    decoded: list[DecodedSlang]  # newly discovered terms only

    signals: list[TermSignal]
