"""Scout: one LLM step that reads a day's posts and proposes candidate slang terms.

Not an agent: it doesn't choose tools or loop. Code sends posts in batches, the LLM
returns structured output, and plain code checks and merges the answers.
"""

import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from langchain_core.language_models import BaseChatModel

from slangking import db
from slangking.llm import ask_structured
from slangking.prompts import SCOUT_PROMPT
from slangking.schemas import ScoutOutput


@dataclass
class Candidate:
    term: str
    why: str
    posts: list[dict] = field(default_factory=list)  # every post that uses the term

    @property
    def authors(self) -> int:
        return len({p["author_handle"] for p in self.posts})


def run_scout(
    conn: sqlite3.Connection,
    llm: BaseChatModel,
    model: tuple[str, str],  # (provider, model name), for the usage log
    day: date,
    batch_size: int,
    max_candidates: int,
    skip: set[str] = frozenset(),
    known: set[str] = frozenset(),
    purpose: str = "scout",
) -> list[Candidate]:
    groups = group_by_text(db.posts_on(conn, day))
    texts = list(groups)  # one entry per distinct text

    found: dict[str, Candidate] = {}
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        prompt = "Posts:\n" + "\n".join(f"[{i}] {text}" for i, text in enumerate(batch, 1))
        reply = ask_structured(llm, ScoutOutput, SCOUT_PROMPT, prompt)
        db.log_llm_call(
            conn,
            provider=model[0],
            model=model[1],
            purpose=purpose,
            latency_ms=reply.latency_ms,
            created_at=datetime.now(UTC).isoformat(),
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
        )
        if reply.parsed is None:
            continue  # the answer didn't fit the schema; skip this batch, don't crash

        for t in reply.parsed.terms:
            term = normalize(t.term)
            if not term or term in skip:
                continue
            # Hallucination guard: only keep cited posts that really contain the term.
            cited = [batch[n - 1] for n in t.post_numbers if 1 <= n <= len(batch)]
            cited = [text for text in cited if term in text.lower()]
            if not cited:
                continue
            name = _pick_name(term, known, found)
            candidate = found.setdefault(name, Candidate(name, t.why))
            for text in cited:
                candidate.posts.extend(groups[text])  # all posts sharing this text

    for c in found.values():
        c.posts = _unique(c.posts)  # the same post can be cited from two batches
    ranked = sorted(found.values(), key=lambda c: c.authors, reverse=True)
    return ranked[:max_candidates]


def same_term(a: str, b: str) -> bool:
    """True if one term contains the other as whole words: 'tensored' / 'absolutely tensored'.

    Haiku sometimes picks a slightly different span on different days; this stops one
    term from being saved (and investigated) twice under two names.
    """
    return f" {a} " in f" {b} " or f" {b} " in f" {a} "


def _pick_name(term: str, known: set[str], found: dict[str, Candidate]) -> str:
    """The name to file `term` under. A term we already track keeps its name. Among
    today's new terms, the longer (more specific) name wins."""
    for k in sorted(known):
        if same_term(term, k):
            return k
    for k in list(found):
        if same_term(term, k):
            if len(term) > len(k):  # rename to the longer name
                found[term] = found.pop(k)
                found[term].term = term
                return term
            return k
    return term


def group_by_text(posts: list[dict]) -> dict[str, list[dict]]:
    """Group posts with identical text, so each text is sent to the LLM only once."""
    groups: dict[str, list[dict]] = {}
    for p in posts:
        groups.setdefault(p["text"], []).append(p)
    return groups


def normalize(term: str) -> str:
    """'  "Context Goblin" ' -> 'context goblin'"""
    return " ".join(term.strip().strip("\"'“”‘’").lower().split())


def _unique(posts: list[dict]) -> list[dict]:
    seen: dict[tuple[str, str], dict] = {}
    for p in posts:
        seen.setdefault((p["platform"], p["id"]), p)
    return list(seen.values())
