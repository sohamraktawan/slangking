"""Safety filter: no sexual content, slurs or hate terms may reach public tables.

Two layers:
1. Word list (plain code): free and predictable, but only knows words already listed.
2. One LLM call per day for new terms that pass the list: catches new coded terms.
   Haiku today; a fine-tuned small model later (set SAFETY_LLM_PROVIDER / _MODEL).
Every decision is saved to safety_checks, which becomes training data for that model.
"""

import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from langchain_core.language_models import BaseChatModel

from slangking import db
from slangking.llm import ask_structured
from slangking.prompts import SAFETY_PROMPT, quote_post
from slangking.schemas import SafetyOutput
from slangking.scout import Candidate, normalize

HIDDEN = "(hidden: matched the word list)"  # what public_text returns for a word-list hit
EXAMPLES_PER_TERM = 2  # example posts shown to the LLM per term (context costs tokens)


def load_blocklist(path: Path) -> re.Pattern:
    """Compile the word list into one regex that matches whole words, any case."""
    words = [w.strip() for w in path.read_text().splitlines()]
    words = [w for w in words if w and not w.startswith("#")]
    # Longest first, so a phrase wins over a shorter word inside it.
    alternatives = "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
    # (?<!\w) / (?!\w) = "not touching another letter or digit": whole-word matching.
    return re.compile(rf"(?<!\w)(?:{alternatives})(?!\w)", re.IGNORECASE)


def filter_candidates(
    conn: sqlite3.Connection,
    llm: BaseChatModel,
    model: tuple[str, str],  # (provider, model name)
    candidates: list[Candidate],
    blocklist: re.Pattern,
) -> tuple[list[Candidate], list[str]]:
    """Split candidates into (kept, blocked). Kept candidates keep only clean posts."""
    known = db.known_terms(conn)  # already checked on an earlier day
    kept: list[Candidate] = []
    blocked: list[str] = []
    to_ask: list[Candidate] = []

    for c in candidates:
        if c.term in known:
            kept.append(c)
        elif blocklist.search(c.term):
            _log(conn, c.term, True, "other", "matched the word list", "blocklist")
            blocked.append(c.term)
        else:
            to_ask.append(c)

    if to_ask:
        verdicts = _ask_llm(conn, llm, model, to_ask, blocklist)
        if verdicts is None:
            # The LLM call failed. Don't keep or block anything new today: the Scout
            # will propose these terms again tomorrow.
            to_ask = []
        for c in to_ask:
            verdict = verdicts.get(c.term)
            if verdict is None:  # no verdict = not proven safe = blocked (fail closed)
                _log(conn, c.term, True, "other", "no verdict returned", model[1])
                blocked.append(c.term)
            elif verdict.unsafe:
                _log(conn, c.term, True, verdict.category, verdict.reason, model[1])
                blocked.append(c.term)
            else:
                _log(conn, c.term, False, verdict.category, verdict.reason, model[1])
                kept.append(c)

    # Example posts must be clean too: drop any post that matches the word list.
    for c in kept:
        c.posts = [p for p in c.posts if not blocklist.search(p["text"])]
    return kept, blocked


def public_text(text: str, handles: set[str], blocklist: re.Pattern) -> str:
    """Make agent-written text fit for the website: no @mentions or author handles (we
    never say who), and nothing from the word list."""
    text = re.sub(r"@[\w.]+", "someone", text)
    for h in handles:
        text = re.sub(rf"\b{re.escape(h)}\b", "someone", text, flags=re.I)
    if blocklist.search(text):
        return HIDDEN
    return text


def _ask_llm(conn, llm, model, candidates, blocklist) -> dict | None:
    lines = []
    for c in candidates:  # one block per term; post text only inside <post> tags
        examples = [p["text"] for p in c.posts if not blocklist.search(p["text"])]
        shown = " ".join(quote_post(t) for t in examples[:EXAMPLES_PER_TERM])
        term = " ".join(c.term.split())  # the term comes from posts too: keep it on one line
        lines.append(f'- term: "{term}"\n  example posts: {shown}')
    reply = ask_structured(llm, SafetyOutput, SAFETY_PROMPT, "Terms:\n" + "\n".join(lines))
    db.log_llm_call(
        conn,
        provider=model[0],
        model=model[1],
        purpose="safety",
        latency_ms=reply.latency_ms,
        created_at=_now(),
        input_tokens=reply.input_tokens,
        output_tokens=reply.output_tokens,
    )
    if reply.parsed is None:
        return None
    return {normalize(v.term): v for v in reply.parsed.verdicts}


def _log(conn, term, unsafe, category, reason, checked_by) -> None:
    db.log_safety_check(conn, term, unsafe, category, reason, checked_by, _now())


def _now() -> str:
    return datetime.now(UTC).isoformat()
