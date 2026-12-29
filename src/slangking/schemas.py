"""Pydantic models for LLM answers. The model must reply in exactly these shapes.

The Field descriptions are sent to the model as part of the schema, so they double as
instructions.
"""

from typing import Literal

from pydantic import BaseModel, Field

# --- Scout --------------------------------------------------------------------------------
# The Scout's answer per term is generated from its checklist (scout.py: scout_models):
# ScoutTermHead fields, then one field per checklist item, `other`, then ScoutVerdict fields.


class ScoutTermHead(BaseModel):
    term: str = Field(description="The term exactly as it appears in the posts (1-3 words).")
    post_numbers: list[int] = Field(description="Numbers of the posts that use the term.")


class ScoutVerdict(BaseModel):
    verdict: Literal["candidate", "not_candidate"] = Field(
        description="candidate: could be new slang, worth investigating. not_candidate: not."
    )
    confidence: float = Field(ge=0, le=1, description="0-1: how sure you are.")
    reason: str = Field(description="One short sentence: why.")


class SafetyVerdict(BaseModel):
    term: str
    unsafe: bool
    category: Literal["none", "sexual", "slur", "hate", "other"]
    reason: str = Field(description="One short sentence.")


class SafetyOutput(BaseModel):
    verdicts: list[SafetyVerdict]


class RisingVerdict(BaseModel):
    """The Investigator's answer: is this a rising slang term?

    The answer tool the agent calls is generated from its checklist (investigator.py:
    verdict_model): one field per checklist item, `other`, then these fields."""

    verdict: Literal["rising", "too_early", "not_rising"] = Field(
        description="rising: new slang that is spreading. too_early: maybe, but too little"
        " history to tell yet. not_rising: not rising slang (see kind)."
    )
    kind: Literal[
        "new_slang", "new_meaning", "established_word", "mainstream", "product_or_name",
        "jargon", "one_group", "spam", "typo", "other",
    ] = Field(description="What the term is.")  # fmt: skip
    reason: str = Field(description="2-3 sentences naming the numbers your verdict rests on.")
    confidence: float = Field(ge=0, le=1, description="0-1: how sure you are.")
    recheck_in_days: int = Field(
        default=0, ge=0, le=14, description="For too_early: when to look again (1-14 days)."
    )


class LifecycleVerdict(BaseModel):
    """The Lifecycle Manager's answer: where is this watched term in its lifecycle?

    The answer tool is generated from its checklist (lifecycle.py: verdict_model): one field
    per checklist item, `other`, then these fields."""

    verdict: Literal["still_rising", "peaking", "took_off", "dead", "false_alarm"] = Field(
        description="still_rising: still spreading. peaking: big, but growth is stalling (keep"
        " watching). took_off: most people know it now (a success). dead: it really spread,"
        " then faded away. false_alarm: over its whole history it never really rose."
    )
    reason: str = Field(description="2-3 sentences naming the numbers your verdict rests on.")
    confidence: float = Field(ge=0, le=1, description="0-1: how sure you are.")
    next_check_in_days: int = Field(
        default=3, ge=1, le=14,
        description="For still_rising and peaking: when to look again (1-14 days; sooner if"
        " it moves fast).",
    )  # fmt: skip


class Example(BaseModel):
    """An example sentence the Decoder writes itself, so no real post is published."""

    text: str = Field(
        description="A short sentence you wrote that uses the term the way the posts do. Your"
        " own words: never copy a post. No names or @handles."
    )
    based_on: str = Field(description="Id (like 'bluesky:3lxyz') of the post you based it on.")


class Decoding(BaseModel):
    """The Decoder's answer: what the term means."""

    meaning: str = Field(description="What the term means, in one or two plain sentences.")
    usage: str = Field(description="How it is used: part of speech and tone. One sentence.")
    who_uses_it: str = Field(
        description="What kind of people use it, from their bios, as a group (e.g. 'ML"
        " engineers'). Never a name or @handle."
    )
    other_senses: list[str] = Field(
        default=[], description="Other meanings people use it with, if posts disagree."
    )
    examples: list[Example] = Field(
        description="2-3 example sentences you wrote, each based on a post you read."
    )
    confidence: float = Field(
        ge=0, le=1, description="0-1: how clear and consistent the evidence is."
    )
    evidence_note: str = Field(description="One sentence: what evidence this is based on.")
    sources: list[str] = Field(default=[], description="URLs of web pages you relied on.")
    # Required (no default): a missing safety answer is not a "safe" answer.
    safety: Literal["safe", "sexual", "slur", "hate", "other_unsafe"] = Field(
        description="Is the meaning (or how posts use it) sexual, a slur or hateful, including"
        " coded or dog-whistle use? When unsure, not safe."
    )
    safety_reason: str = Field(default="", description="If not safe: why, in one sentence.")


class WebPage(BaseModel):
    url: str
    title: str = ""
    says: str = Field(default="", description="What the page says the term means. One line.")
    date: str | None = Field(default=None, description="Publication date YYYY-MM-DD, if shown.")


class WebPages(BaseModel):
    pages: list[WebPage]
