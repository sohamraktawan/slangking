"""Verifier: checks the Investigator's claim with grounded, tool-based checks.

    report (term, meaning, confidence, evidence ids)        <- clean context: nothing else
      -> mandatory checks (plain code): moderation, account concentration   fatal -> reject
      -> tools, by VERIFIER_MODE:
           agent: the LLM picks tools (shared agent loop), parallel calls allowed
           fixed: every tool in a fixed order, stop at the first fatal check
           none:  no Verifier, accept (baseline for evals)
      -> decide (one LLM call over the checks) -> code rules -> VerifierResult

Code rules on top of the LLM's decision: any fatal check -> reject; a reject with no
fatal or weakening check behind it -> disputed; an unreadable decision -> disputed.
"""

import re
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime

from langchain_core.messages import HumanMessage

from slangking import db
from slangking.agent_loop import Models, build_agent_loop, log_call, run_loop
from slangking.budget import BudgetGuard
from slangking.config import Settings
from slangking.llm import ask_structured
from slangking.lookups import Lookups
from slangking.prompts import VERIFIER_DECIDE_PROMPT, VERIFIER_PROMPT
from slangking.schemas import Check, VerifierDecision, VerifierResult
from slangking.verifier_checks import account_concentration, moderation_check
from slangking.verifier_tools import (
    REGISTRY,
    ToolArgs,
    VerifierBudget,
    VerifyContext,
    as_langchain_tools,
    run_tool,
)

FIXED_ORDER = ["entity_lookup", "arxiv_search", "web_search", "fresh_sample", "meaning_fit_judge"]


@dataclass
class Report:
    """The Investigator's final report: all the Verifier is allowed to see."""

    term: str
    meaning: str
    confidence: float
    evidence_ids: list[str]  # every post the Investigator read
    example_texts: list[str]  # the posts it chose as examples (for the moderation check)


@dataclass
class VerifierKit:
    conn: sqlite3.Connection
    settings: Settings
    models: Models  # agent = picks tools; conclude = decision and small judgements
    bluesky: BudgetGuard
    blocklist: re.Pattern
    lookups: Lookups
    lock: threading.Lock  # the same lock `lookups` uses


def verify(
    kit: VerifierKit,
    report: Report,
    day: date,
    on_step: Callable[[str, dict], None] | None = None,
) -> VerifierResult:
    s = kit.settings
    started = time.perf_counter()
    budget = VerifierBudget(
        s.verifier_max_tool_calls,
        s.verifier_max_cost_usd,
        (s.llm_input_usd_per_mtok, s.llm_output_usd_per_mtok, s.web_search_usd),
    )
    ctx = VerifyContext(
        kit.conn, s, report.term, report.meaning, day, set(report.evidence_ids), kit.bluesky,
        kit.models.conclude, kit.lookups, budget, kit.lock,
    )  # fmt: skip

    if s.verifier_mode == "none":
        result = VerifierResult(verdict="accept", checks=[], reason="Verifier off (mode none).")
        return _finish(kit, ctx, result, day, started)

    # 1. Mandatory checks, plain code. A fatal one ends it here: no tools are called.
    with kit.lock:
        posts = db.term_author_stats(kit.conn, report.term, day)
    mandatory = [
        moderation_check(report.term, report.meaning, report.example_texts, kit.blocklist),
        account_concentration(posts, s.concentration_max_top3),
    ]
    ctx.checks.extend(mandatory)
    if fatal := [c for c in mandatory if c.effect == "fatal"]:
        result = VerifierResult(verdict="reject", checks=ctx.checks, reason=_why_fatal(fatal[0]))
        return _finish(kit, ctx, result, day, started)

    # 2. Tools: chosen by the agent, or all of them in a fixed order.
    if s.verifier_mode == "fixed":
        _run_fixed(ctx)
    else:
        _run_agent(kit, ctx, report, on_step)

    # 3. Decide, then apply the hard rules.
    decision = _decide(kit, ctx, report)
    result = apply_rules(decision, ctx.checks)
    return _finish(kit, ctx, result, day, started)


def _run_fixed(ctx: VerifyContext) -> None:
    by_name = {t.name: t for t in REGISTRY}
    for name in FIXED_ORDER:
        if not ctx.budget.ok():
            break
        run_tool(ctx, by_name[name], ToolArgs(why="fixed order"))
        if any(c.effect == "fatal" for c in ctx.checks):
            break  # early exit


def _run_agent(kit: VerifierKit, ctx: VerifyContext, report: Report, on_step) -> None:
    graph = build_agent_loop(
        kit.conn,
        kit.models,
        as_langchain_tools(ctx),
        ctx.budget.ok,
        kit.settings.verifier_max_rounds,
        VERIFIER_PROMPT,
        "verifier",
        lambda state: {"result": {}},  # the decision is a separate step (same for all modes)
        on_usage=lambda u: ctx.budget.add_tokens(
            u.get("input_tokens", 0), u.get("output_tokens", 0)
        ),
    )
    mandatory = "\n".join(_line(c) for c in ctx.checks)
    first = (
        f'Claim: "{report.term}" is new slang meaning: {report.meaning}\n'
        f"Investigator confidence: {report.confidence:.2f}; based on "
        f"{len(report.evidence_ids)} posts.\nMandatory checks (passed):\n{mandatory}\n"
        f"Budget: {kit.settings.verifier_max_tool_calls} tool calls."
    )
    run_loop(graph, report.term, [HumanMessage(first)], on_step)


def _decide(kit: VerifierKit, ctx: VerifyContext, report: Report) -> VerifierDecision | None:
    checks = "\n".join(_line(c) for c in ctx.checks)
    prompt = f'Claim: "{report.term}" means: {report.meaning}\n\nChecks:\n{checks}'
    reply = ask_structured(kit.models.conclude, VerifierDecision, VERIFIER_DECIDE_PROMPT, prompt)
    log_call(kit.conn, kit.models, "verifier_decide", reply.usage, reply.latency_ms)
    ctx.budget.add_tokens(reply.input_tokens, reply.output_tokens)
    return reply.parsed


def apply_rules(decision: VerifierDecision | None, checks: list[Check]) -> VerifierResult:
    """Code has the last word: the verdict must follow from grounded checks."""
    fatal = [c for c in checks if c.effect == "fatal"]
    weakening = [c for c in checks if c.effect == "weakening"]
    if fatal:
        return VerifierResult(verdict="reject", checks=checks, reason=_why_fatal(fatal[0]))
    if decision is None:
        return VerifierResult(verdict="disputed", checks=checks, reason="Decision unreadable.")
    if decision.verdict == "reject" and not weakening:
        reason = f"Rejection not backed by any check ({decision.reason})"
        return VerifierResult(verdict="disputed", checks=checks, reason=reason)
    request = decision.reinvestigate_request.strip() or None
    return VerifierResult(
        verdict=decision.verdict,
        checks=checks,
        reason=decision.reason,
        reinvestigate_request=request if decision.verdict != "reject" else None,
    )


def _finish(kit, ctx: VerifyContext, result: VerifierResult, day: date, started: float):
    db.save_verification(
        kit.conn,
        ctx.tool_log,
        term=ctx.term,
        day=day,
        mode=kit.settings.verifier_mode,
        verdict=result.verdict,
        reason=result.reason,
        checks=[c.model_dump() for c in result.checks],
        reinvestigate_request=result.reinvestigate_request,
        tool_calls=ctx.budget.calls,
        api_calls=ctx.budget.api_calls,
        input_tokens=ctx.budget.input_tokens,
        output_tokens=ctx.budget.output_tokens,
        cost_usd=round(ctx.budget.cost, 5),
        latency_ms=round((time.perf_counter() - started) * 1000),
        created_at=datetime.now(UTC).isoformat(),
    )
    return result


def _line(c: Check) -> str:
    note = f" ({c.note})" if c.note else ""
    return f"- {c.name}: {c.measured} [{c.effect}; threshold: {c.threshold}]{note}"


def _why_fatal(c: Check) -> str:
    return f"{c.name}: {c.measured} ({c.threshold})"
