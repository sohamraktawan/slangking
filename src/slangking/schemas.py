"""Domain models shared across the app."""

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Post(BaseModel):
    id: str
    text: str
    author_id: str | None = None
    created_at: str | None = None
    lang: str | None = None
    likes: int = 0
    reposts: int = 0
    replies: int = 0
    quotes: int = 0


class TermStatus(StrEnum):
    TRACKING = "tracking"  # known, not (or no longer) accelerating
    RISING = "rising"  # accelerating but still niche: the early-warning flag
    MAINSTREAM = "mainstream"  # crossed the mainstream volume threshold (terminal)


# --- LLM structured outputs ---


class SlangCandidate(BaseModel):
    term: str = Field(description="The slang word or phrase, normalized to lowercase.")
    post_ids: list[str] = Field(description="IDs of the posts where this term appears.")


class CandidateList(BaseModel):
    candidates: list[SlangCandidate]


class DecodedSlang(BaseModel):
    term: str
    meaning: str = Field(description="Plain-English definition as used in these posts.")
    part_of_speech: str
    vibe: Literal["positive", "negative", "neutral", "ironic"]
    origin: str | None = Field(default=None, description="Likely origin, if known.")
    example: str = Field(description="A short example sentence using the term.")
    confidence: float = Field(ge=0, le=1, description="Confidence that the meaning is correct.")


class DecodedList(BaseModel):
    items: list[DecodedSlang]


# --- Pipeline output ---


class TermSignal(BaseModel):
    """A term's trend reading for one daily run."""

    term: str
    status: TermStatus
    growth: float
    recent_volume: float
    newly_flagged: bool = False
    newly_mainstream: bool = False


class LeadTimeStats(BaseModel):
    flagged: int  # terms SlangKing ever flagged as rising
    went_mainstream: int  # of those, how many later crossed the mainstream threshold
    avg_lead_days: float | None
    median_lead_days: float | None

    @property
    def hit_rate(self) -> float | None:
        return self.went_mainstream / self.flagged if self.flagged else None


class TermRecord(BaseModel):
    term: str
    meaning: str | None
    vibe: str | None
    status: TermStatus
    first_seen: date
    first_flagged: date | None
    mainstream_at: date | None
    last_growth: float | None
    last_volume: float | None
