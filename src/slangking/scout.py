"""Scout: one LLM step that reads a day's posts and proposes candidate terms.

Not an agent: it doesn't choose tools or loop.
1. Code computes signals for every phrase in today's posts first (scout_signals.py).
2. Code sends posts in batches, each with a table of its most novel phrases. The LLM picks
   terms and, for each, answers the Scout checklist (config/checklists/) and decides:
   candidate or not_candidate.
3. Plain code checks and merges the answers, and logs every checklist answer.
The Investigator makes the real decision later.

Its reason always starts with counts made by code ("seen in 14 posts by 11 accounts today,
3 asking what it means"), never by the LLM.
"""

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field, create_model

from slangking import db
from slangking.agent_loop import thinking_text
from slangking.checklists import Checklist, answer_model, fields_of, item_answers, render
from slangking.llm import ask_structured
from slangking.prompts import SCOUT_PROMPT
from slangking.schemas import ScoutTermHead, ScoutVerdict
from slangking.scout_signals import PhraseStats

TABLE_SIZE = 40  # phrases shown per batch (a prompt-size cap, not a decision rule)

QUESTION_PHRASES = (
    "what does",
    "what's a",
    "what is a",
    "meaning of",
    "why is everyone saying",
    "who started saying",
)


def is_question(text: str) -> bool:
    """'what does "context goblin" mean?' -> True; 'I'm a context goblin' -> False."""
    text = text.lower()
    return any(phrase in text for phrase in QUESTION_PHRASES)


@dataclass
class Candidate:
    term: str
    why: str  # the LLM's checklist reason
    checklist: dict = field(default_factory=dict)  # item -> {"answer", "evidence"}
    posts: list[dict] = field(default_factory=list)  # every post today that contains the term

    @property
    def authors(self) -> int:
        return len({p["author_handle"] for p in self.posts})

    @property
    def reason(self) -> str:
        """Counts by code, then the LLM's checklist reason."""
        asking = sum(is_question(p["text"]) for p in self.posts)
        counts = f"seen in {len(self.posts)} posts by {self.authors} accounts today"
        if asking:
            counts += f", {asking} asking what it means"
        return f"{counts}. {self.why}"


def scout_models(checklist: Checklist) -> tuple[type[BaseModel], type[BaseModel]]:
    """The Scout's answer schemas, generated from its checklist: one term, and the list."""
    term_model = answer_model(
        checklist, "ScoutTerm", "One term the Scout picked, with its checklist.",
        head=fields_of(ScoutTermHead), tail=fields_of(ScoutVerdict),
    )  # fmt: skip
    output = create_model(
        "ScoutOutput", terms=(list[term_model], Field(description="The terms you picked."))
    )
    return term_model, output


def run_scout(
    conn: sqlite3.Connection,
    llm: BaseChatModel,
    model: tuple[str, str],  # (provider, model name), for the usage log
    day: date,
    batch_size: int,
    max_candidates: int,
    checklist: Checklist,
    skip: set[str] = frozenset(),
    known: set[str] = frozenset(),
    purpose: str = "scout",
) -> list[Candidate]:
    posts = db.posts_on(conn, day)
    groups = group_by_text(posts)
    texts = list(groups)  # one entry per distinct text
    stats = PhraseStats(conn, day, posts)  # the signals, computed before any LLM call
    _, output_model = scout_models(checklist)
    system = SCOUT_PROMPT + "\n\n" + render(checklist)

    found: dict[str, Candidate] = {}
    for batch_no, start in enumerate(range(0, len(texts), batch_size), 1):
        batch = texts[start : start + batch_size]
        table = stats.table(batch, TABLE_SIZE)
        prompt = (
            "PHRASE TABLE:\n" + "\n".join(r.line() for r in table)
            + "\n\nPosts:\n" + "\n".join(f"[{i}] {text}" for i, text in enumerate(batch, 1))
        )  # fmt: skip
        reply = ask_structured(llm, output_model, system, prompt)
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
        steps = [{"kind": "system", "content": system}, {"kind": "prompt", "content": prompt}]
        if thinking := thinking_text(reply.raw):
            steps.append({"kind": "thinking", "content": thinking})
        answer = reply.parsed.model_dump() if reply.parsed is not None else None
        steps.append({"kind": "answer", "content": answer})
        run_id = f"{purpose}:{day.isoformat()}:{batch_no}"
        db.save_trace(conn, purpose, run_id, "", day, steps)
        if reply.parsed is None:
            continue  # the answer didn't fit the schema; skip this batch, don't crash

        in_table = {r.phrase for r in table}
        for t in reply.parsed.terms:
            term = normalize(t.term)
            if not term or term in skip:
                continue
            # Hallucination guard: a cited post must really contain the term.
            cited = [batch[n - 1] for n in t.post_numbers if 1 <= n <= len(batch)]
            if not any(term in text.lower() for text in cited):
                continue
            signals = {**stats.get(term).as_dict(), "in_table": term in in_table}
            answers = {**t.model_dump(exclude={"post_numbers"}), "term": term}
            db.save_checklist_run(conn, purpose, term, day, checklist, signals, answers, model[1])
            if t.verdict != "candidate":
                continue
            name = _pick_name(term, known, found)
            candidate = found.setdefault(name, Candidate(name, t.reason))
            candidate.checklist = item_answers(t, checklist)

    for c in found.values():  # count every post today that contains the term, not just cited
        c.posts = [p for p in posts if contains(p["text"], c.term)]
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
    """'  "Context Goblin" ' -> 'context goblin'; '$GPTCOIN' -> 'gptcoin' (cashtag)"""
    return " ".join(term.strip().strip("\"'“”‘’").lstrip("$#").lower().split())


def contains(text: str, term: str) -> bool:
    """The term starts a word in the text: 'sloptimize' matches 'sloptimized',
    'moe' doesn't match 'someone'."""
    return re.search(rf"(?<!\w){re.escape(term)}", text.lower()) is not None
