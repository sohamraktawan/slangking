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


Reason = Literal[
    "none",
    "typo",
    "brand_or_name",
    "one_person",
    "bot_or_spam",
    "already_mainstream",
    "not_slang",
    "no_agreed_meaning",
]


class SkepticVerdict(BaseModel):
    decision: Literal["pass", "reject", "challenge"]
    reason: Reason = Field(description='Why it fails; "none" if it passes.')
    explanation: str = Field(description="One or two sentences, citing the evidence.")
    objection: str = Field(
        default="",
        description="Only for challenge: what exactly the investigator must check or fix.",
    )
