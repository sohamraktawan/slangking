"""The Verifier's tools, as a registry.

Each tool is one `VerifierTool` entry: name, description, an arguments model (always with a
`why`, which is logged) and a `run` function that returns a `Check` computed by code.
`as_langchain_tools` turns the registry into tools the agent can call, adding the budget,
logging and grounding rules in one place. To add a tool: write its `run` and add an entry
to REGISTRY. No agent code changes.
"""

import re
import sqlite3
import threading
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from slangking import db
from slangking.budget import BudgetGuard
from slangking.config import Settings
from slangking.investigator_tools import COMMUNITY, is_question, post_dict
from slangking.llm import ask_structured
from slangking.lookups import Lookups, Usage
from slangking.prompts import MEANING_FIT_PROMPT
from slangking.schemas import Check, MeaningFit

# Words in an entity description that mean "this is a product, company, person or model".
ENTITY_KINDS = (
    "company", "corporation", "startup", "product", "software", "app", "application",
    "brand", "model", "language model", "chatbot", "person", "born", "businessman",
    "entrepreneur", "researcher", "programming language", "framework", "library", "game",
)  # fmt: skip


@dataclass
class VerifierBudget:
    """Per-term limits. Reserve a call before running it; add costs after."""

    max_calls: int
    max_cost: float
    prices: tuple[float, float, float]  # USD: per 1M input tokens, per 1M output tokens, per search
    calls: int = 0
    cost: float = 0.0
    api_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    def ok(self) -> bool:
        return self.calls < self.max_calls and self.cost < self.max_cost

    def add(self, usage: Usage) -> None:
        self.api_calls += usage.api_calls
        self.add_tokens(usage.input_tokens, usage.output_tokens)
        self.cost += usage.searches * self.prices[2]

    def add_tokens(self, input_tokens: int, output_tokens: int) -> None:
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.cost += (input_tokens * self.prices[0] + output_tokens * self.prices[1]) / 1e6


@dataclass
class VerifyContext:
    """Everything a tool may use. Built per term; the claim is all the Verifier knows."""

    conn: sqlite3.Connection
    settings: Settings
    term: str
    meaning: str
    day: date
    evidence_ids: set[str]  # posts the Investigator read: fresh_sample must avoid them
    bluesky: BudgetGuard
    judge_llm: BaseChatModel  # small, clean-context LLM calls (meaning fit)
    lookups: Lookups
    budget: VerifierBudget
    lock: threading.Lock  # the ONE lock for the DB connection and shared state (also used
    # by `lookups`); network calls run outside it, so independent tools run in parallel
    checks: list[Check] = field(default_factory=list)
    tool_log: list[dict] = field(default_factory=list)
    fresh_posts: list[dict] = field(default_factory=list)


class ToolArgs(BaseModel):
    why: str = Field(description="One short sentence: why this check, now.")


@dataclass(frozen=True)
class VerifierTool:
    name: str
    description: str
    run: Callable[[VerifyContext, ToolArgs], tuple[Check, Usage]]
    args: type[ToolArgs] = ToolArgs


# --- the tools --------------------------------------------------------------------------------


def web_search(ctx: VerifyContext, args: ToolArgs) -> tuple[Check, Usage]:
    s = ctx.settings
    result = ctx.lookups.web(ctx.term, ctx.meaning, ctx.day)
    same = [p for p in result.pages if p.same_meaning]
    dates = sorted(p.date for p in same if p.date)
    n = len(same)
    effect = "fatal" if n >= s.web_pages_fatal else ("weakening" if n else "ok")
    other = len(result.pages) - n
    note = f"earliest explainer {dates[0]}" if dates else "no dated explainer"
    if other:
        note += f"; {other} page(s) about a different meaning not counted"
    return Check(
        name="web_search",
        measured=n,
        threshold=f">= {s.web_pages_fatal} explainer pages for this meaning is fatal; 1+ weakens",
        evidence=[p.url for p in same] or [result.query_note],
        effect=effect,
        note=note,
    ), result.usage


def entity_lookup(ctx: VerifyContext, args: ToolArgs) -> tuple[Check, Usage]:
    found, usage = ctx.lookups.entity(ctx.term, ctx.day)
    term = ctx.term.lower()

    def is_kind(e: dict) -> bool:
        return any(k in e.get("description", "").lower() for k in ENTITY_KINDS)

    exact = [e for e in found if base_name(e["label"]) == term and is_kind(e)]
    close = [e for e in found if term in e["label"].lower() and is_kind(e) and e not in exact]
    matches = exact or close
    if matches:
        measured = f"{matches[0]['label']}: {matches[0]['description']}"
        evidence = [e["url"] for e in matches]
    else:
        measured = "no matching entity"
        evidence = [f'Wikipedia/Wikidata "{ctx.term}": {len(found)} results, none an entity']
    return Check(
        name="entity_lookup",
        measured=measured,
        threshold="exact match with a product/company/person/model is fatal; close match weakens",
        evidence=evidence,
        effect="fatal" if exact else ("weakening" if close else "ok"),
    ), usage


def base_name(label: str) -> str:
    """Wikipedia disambiguates with a qualifier in brackets: "Claude (AI)" -> "claude"."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", label).strip().lower()


def arxiv_search(ctx: VerifyContext, args: ToolArgs) -> tuple[Check, Usage]:
    s = ctx.settings
    result, usage = ctx.lookups.arxiv(ctx.term, ctx.day)
    n = result["total"]
    effect = "fatal" if n >= s.arxiv_fatal else ("weakening" if n >= s.arxiv_weak else "ok")
    return Check(
        name="arxiv_search",
        measured=n,
        threshold=f">= {s.arxiv_fatal} papers is fatal (jargon); >= {s.arxiv_weak} weakens",
        evidence=[f"arXiv:{p['id']} {p['title']}" for p in result["papers"]]
        or [f'arXiv title/abstract "{ctx.term}": 0 papers'],
        effect=effect,
    ), usage


def fresh_sample(ctx: VerifyContext, args: ToolArgs) -> tuple[Check, Usage]:
    """Posts using the term that the Investigator never saw: stored first, then Bluesky."""
    s, usage = ctx.settings, Usage()
    want = s.verifier_fresh_posts
    with ctx.lock:
        stored = db.search_posts_text(ctx.conn, ctx.term, ctx.day, 500)
    fresh = [p for p in stored if _key(p) not in ctx.evidence_ids and not is_question(p["text"])]
    fresh = fresh[:want]
    if len(fresh) < want:
        with ctx.lock:  # BudgetGuard reads and writes the DB too
            posts = ctx.bluesky.search_term(ctx.term, want, ctx.day, COMMUNITY)
            db.save_posts(ctx.conn, posts, ctx.day, COMMUNITY, f"term:{ctx.term}")
        usage.api_calls += 1
        more = [post_dict(p, ctx.day) for p in posts]
        seen = ctx.evidence_ids | {_key(p) for p in fresh}
        fresh += [p for p in more if _key(p) not in seen and not is_question(p["text"])]
        fresh = fresh[:want]
    with ctx.lock:
        ctx.fresh_posts = fresh
    return Check(
        name="fresh_sample",
        measured=len(fresh),
        threshold=f"< {s.fresh_min_posts} fresh posts weakens (thin evidence)",
        evidence=[_key(p) for p in fresh] or [f'0 posts with "{ctx.term}" outside the evidence'],
        effect="weakening" if len(fresh) < s.fresh_min_posts else "ok",
    ), usage


def meaning_fit_judge(ctx: VerifyContext, args: ToolArgs) -> tuple[Check, Usage]:
    """Clean-context LLM call labels each fresh post; code computes the share."""
    s = ctx.settings
    posts = list(ctx.fresh_posts)
    if not posts:  # no evidence: this check will be discarded
        return Check(name="meaning_fit_judge", measured="no fresh posts (call fresh_sample first)",
                     threshold="", evidence=[], effect="ok"), Usage()  # fmt: skip
    listing = "\n".join(f"[{i}] {p['text']}" for i, p in enumerate(posts, 1))
    prompt = f'Term: "{ctx.term}"\nClaimed meaning: {ctx.meaning}\n\nPosts:\n{listing}'
    reply = ask_structured(ctx.judge_llm, MeaningFit, MEANING_FIT_PROMPT, prompt)
    usage = Usage(api_calls=1, input_tokens=reply.input_tokens, output_tokens=reply.output_tokens)
    answers = reply.parsed.posts if reply.parsed else []
    labels = {f.number: f.fits for f in answers}
    names = reply.parsed.senses if reply.parsed else []
    senses = {
        f.number: names[f.sense - 1]
        for f in answers
        if 1 <= f.number <= len(posts) and 1 <= f.sense <= len(names)
    }
    judged = [(p, labels[i]) for i, p in enumerate(posts, 1) if i in labels]
    if not judged:
        return Check(name="meaning_fit_judge", measured="judge answer unreadable", threshold="",
                     evidence=[], effect="ok"), usage  # fmt: skip
    share = sum(fits for _, fits in judged) / len(judged)
    fit = Check(
        name="meaning_fit_judge",
        measured=round(share, 2),
        threshold=f"< {s.meaning_fit_min:.0%} of fresh posts explained weakens",
        evidence=[f"{'fits' if fits else 'does not fit'}: {_key(p)}" for p, fits in judged],
        effect="weakening" if share < s.meaning_fit_min else "ok",
    )
    consistency = meaning_consistency(len(judged), senses, s.meaning_consistency_min)
    with ctx.lock:  # a second check from the same call; same grounding rule: evidence or nothing
        if consistency.evidence:
            ctx.checks.append(consistency)
    return fit, usage


def meaning_consistency(judged: int, senses: dict[int, str], minimum: float) -> Check:
    """Do people use the term in ONE sense? Share of judged posts using the most common sense.

    Catches a claim that honestly lists two meanings: it "fits" every post, but people
    don't agree on what the term means. Posts the judge gave no sense count against
    consistency (the denominator is every judged post), so skipping them can't inflate it.
    """
    counts = Counter(name.strip().lower() for name in senses.values() if name.strip())
    if not counts or not judged:
        return Check(name="meaning_consistency", measured="no sense labels", threshold="",
                     evidence=[], effect="ok")  # fmt: skip
    top, n = counts.most_common(1)[0]
    share = n / judged
    unlabelled = judged - sum(counts.values())
    evidence = [f"{sense[:60]}: {count} posts" for sense, count in counts.most_common(3)]
    if unlabelled:
        evidence.append(f"no sense given: {unlabelled} posts")
    return Check(
        name="meaning_consistency",
        measured=round(share, 2),
        threshold=f"< {minimum:.0%} of posts using the most common sense weakens",
        evidence=evidence,
        effect="weakening" if share < minimum else "ok",
        note=f"most common sense: {top[:80]}",
    )


def _key(post: dict) -> str:
    return f"{post['platform']}:{post['id']}"


REGISTRY: list[VerifierTool] = [
    VerifierTool(
        "web_search",
        "Is the term already explained on the web WITH THE CLAIMED MEANING? Counts explainer"
        " pages on credible sites and finds the earliest. Costs money.",
        web_search,
    ),
    VerifierTool(
        "entity_lookup",
        "Is the term the name of a product, company, person or AI model? (Wikipedia, Wikidata)",
        entity_lookup,
    ),
    VerifierTool(
        "arxiv_search",
        "Does the term appear in AI paper titles or abstracts (technical jargon)? (arXiv)",
        arxiv_search,
    ),
    VerifierTool(
        "fresh_sample",
        "Collect new posts using the term that the investigator never saw. Needed before"
        " meaning_fit_judge.",
        fresh_sample,
    ),
    VerifierTool(
        "meaning_fit_judge",
        "What share of the fresh posts does the claimed meaning explain? Call fresh_sample first.",
        meaning_fit_judge,
    ),
]


def run_tool(ctx: VerifyContext, spec: VerifierTool, args: ToolArgs) -> str:
    """Budget, grounding and logging for one tool call. Used by both agent and fixed mode."""
    with ctx.lock:  # reserve a call atomically: parallel calls can't overshoot the budget
        if not ctx.budget.ok():
            return "Budget exhausted: decide with what you have."
        ctx.budget.calls += 1
    start = time.perf_counter()
    check, usage = spec.run(ctx, args)  # network calls happen here, outside the lock
    latency = round((time.perf_counter() - start) * 1000)
    with ctx.lock:
        ctx.budget.add(usage)
        ctx.tool_log.append({
            "tool": spec.name, "why": args.why, "measured": check.measured, "effect": check.effect,
            "api_calls": usage.api_calls, "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens, "latency_ms": latency,
        })  # fmt: skip
        if not check.evidence:  # grounding rule: no evidence, no check
            return f"{spec.name}: result discarded (no evidence). {check.measured}"
        ctx.checks.append(check)
    return check.model_dump_json()


def as_langchain_tools(
    ctx: VerifyContext, registry: list[VerifierTool] | None = None
) -> list[BaseTool]:
    """Turn the registry into LangChain tools the agent can call."""

    def make(spec: VerifierTool) -> BaseTool:
        def call(**kwargs) -> str:
            return run_tool(ctx, spec, spec.args(**kwargs))

        return StructuredTool.from_function(
            func=call, name=spec.name, description=spec.description, args_schema=spec.args
        )

    return [make(spec) for spec in (REGISTRY if registry is None else registry)]
