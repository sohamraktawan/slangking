"""Pydantic models for LLM answers. The model must reply in exactly these shapes.

The Field descriptions are sent to the model as part of the schema, so they double as
instructions.
"""

from typing import Literal

from pydantic import BaseModel, Field


class ScoutTerm(BaseModel):
    term: str = Field(description="The term exactly as it appears in the posts.")
    why: str = Field(description="One short sentence: why this looks like new slang.")
    post_numbers: list[int] = Field(description="Numbers of the posts that use the term.")


class ScoutOutput(BaseModel):
    terms: list[ScoutTerm]


class SafetyVerdict(BaseModel):
    term: str
    unsafe: bool
    category: Literal["none", "sexual", "slur", "hate", "other"]
    reason: str = Field(description="One short sentence.")


class SafetyOutput(BaseModel):
    verdicts: list[SafetyVerdict]


class Investigation(BaseModel):
    meaning: str = Field(description="What the term means, in one or two plain sentences.")
    usage: str = Field(
        description="How it is used: part of speech, tone, who uses it. One sentence."
    )
    example_numbers: list[int] = Field(
        description="Numbers of the 2-3 posts that best show the meaning."
    )
    confidence: float = Field(
        ge=0,
        le=1,
        description="0-1: how sure you are, given how clear and consistent the evidence is.",
    )
    evidence_note: str = Field(description="One sentence: what evidence this is based on.")


# --- Verifier -----------------------------------------------------------------------------

Effect = Literal["fatal", "weakening", "ok"]


class Check(BaseModel):
    """One grounded check. Built by code from a tool result, never written by the LLM."""

    name: str
    measured: float | int | str  # the measured value
    threshold: str  # e.g. ">= 3 pages is fatal"
    evidence: list[str]  # URLs, post ids, paper ids... (a check without evidence is discarded)
    effect: Effect
    note: str = ""


class VerifierDecision(BaseModel):
    """What the LLM decides after the checks. Code then applies hard rules on top."""

    verdict: Literal["accept", "reject", "disputed"]
    reason: str = Field(description="One or two sentences, naming the checks it rests on.")
    relies_on: list[str] = Field(default=[], description="Names of the checks used.")
    reinvestigate_request: str = Field(
        default="",
        description="Only if one targeted re-check by the investigator could settle it: what to"
        " check. Empty otherwise.",
    )


class VerifierResult(BaseModel):
    verdict: Literal["accept", "reject", "disputed"]
    checks: list[Check]
    reason: str
    reinvestigate_request: str | None = None


class PageJudgement(BaseModel):
    url: str
    title: str = ""
    same_meaning: bool = Field(description="Does this page explain the claimed meaning?")
    date: str | None = Field(default=None, description="Publication date YYYY-MM-DD, if shown.")


class PageJudgements(BaseModel):
    pages: list[PageJudgement]


class PostFit(BaseModel):
    number: int
    fits: bool = Field(description="Does the claimed meaning explain how this post uses the term?")
    sense: int = Field(description="Number (1, 2, ...) of the sense in `senses` this post uses.")


class MeaningFit(BaseModel):
    senses: list[str] = Field(
        description="First: the distinct meanings the posts use (1 to 3). Different aspects,"
        " causes or consequences of ONE meaning are one sense.",
    )
    posts: list[PostFit]
