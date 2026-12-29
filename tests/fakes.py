"""A fake chat model for tests: no network, no cost, predictable answers."""

from collections.abc import Callable

from langchain_core.messages import AIMessage


class FakeLLM:
    """Mimics llm.with_structured_output(..., include_raw=True).invoke(messages).

    `answer` gets the user message text and returns the parsed Pydantic object
    (or None to simulate an answer that didn't fit the schema).
    """

    def __init__(self, answer: Callable[[str], object]):
        self.answer = answer
        self.prompts: list[str] = []

    def with_structured_output(self, schema, **kwargs) -> "FakeLLM":
        return self

    def invoke(self, messages) -> dict:
        user_text = messages[-1][1]  # (role, text) tuples, as ask_structured sends them
        self.prompts.append(user_text)
        raw = AIMessage(
            "", usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110}
        )
        return {"raw": raw, "parsed": self.answer(user_text), "parsing_error": None}


_ids = iter(range(1_000_000))


def tool_call(name: str, **args) -> dict:
    return {"name": name, "args": args, "id": f"call_{next(_ids)}", "type": "tool_call"}


class ScriptedAgentLLM:
    """A fake tool-calling LLM: returns the scripted AIMessages in order.

    Script items are lists of tool calls (the agent wants tools) or a string (it's done).
    After the script runs out it just says "done".
    """

    def __init__(self, *script):
        self.script = list(script)
        self.calls = 0

    def bind_tools(self, tools) -> "ScriptedAgentLLM":
        self.tool_names = [getattr(t, "name", getattr(t, "__name__", "")) for t in tools]
        return self

    def invoke(self, messages) -> AIMessage:
        self.calls += 1
        step = self.script.pop(0) if self.script else "done"
        usage = {"input_tokens": 200, "output_tokens": 20, "total_tokens": 220}
        if isinstance(step, str):
            return AIMessage(step, usage_metadata=usage)
        return AIMessage("", tool_calls=step, usage_metadata=usage)


def scout_checklist():
    """The real Scout checklist from config/ (tests check the shipped files load)."""
    from pathlib import Path

    from slangking.checklists import load_checklist
    from slangking.scout_signals import SIGNAL_SOURCES

    return load_checklist(Path("config/checklists/scout_v1.yaml"), Path("config/knobs.yaml"),
                          "scout", SIGNAL_SOURCES)  # fmt: skip


def investigator_checklist():
    from pathlib import Path

    from slangking.checklists import load_checklist
    from slangking.investigator_tools import SIGNAL_SOURCES

    return load_checklist(Path("config/checklists/investigator_v2.yaml"),
                          Path("config/knobs.yaml"), "investigator", SIGNAL_SOURCES)  # fmt: skip


def item_fields(checklist, answer: str = "yes") -> dict:
    """Every checklist item answered the same way, plus an empty `other`."""
    items = {}
    for i in checklist.items:
        items[i.name], items[f"{i.name}_evidence"] = answer, "test"
    return {**items, "other": ""}


def scout_output(terms: list[tuple[str, list[int]]], verdict: str = "candidate",
                 reason: str = "new"):  # fmt: skip
    """A parsed Scout answer: each (term, post_numbers) with a full checklist."""
    from slangking.scout import scout_models

    checklist = scout_checklist()
    term_model, output = scout_models(checklist)
    return output(terms=[
        term_model(term=t, post_numbers=nums, **item_fields(checklist), verdict=verdict,
                   confidence=0.7, reason=reason)
        for t, nums in terms
    ])  # fmt: skip


def rising_verdict(**fields):
    """A RisingVerdict (the generated model) with every checklist item answered."""
    from slangking.investigator import verdict_model

    checklist = investigator_checklist()
    base = {"verdict": "rising", "kind": "new_slang", "reason": "grows fast", "confidence": 0.8}
    return verdict_model(checklist)(**item_fields(checklist), **{**base, **fields})


class Env:
    """Everything an agent needs, on mock data: DB, sources, lookups (no LLM), settings."""

    def __init__(self, blocklist_words: str = "badword", **settings):
        import re
        import threading

        from slangking import db
        from slangking.budget import BudgetGuard
        from slangking.config import Settings
        from slangking.lookups import make_lookups
        from slangking.sources.mock import MockSource

        self.conn = db.connect(":memory:")
        self.lock = threading.Lock()
        self.x = BudgetGuard(MockSource("x"), self.conn, 10_000, 0.0)
        self.bluesky = BudgetGuard(MockSource("bluesky"), self.conn, 10_000, 0.0)
        self.lookups = make_lookups(self.conn, "mock", None, [], 1, 7, self.lock)
        self.settings = Settings(_env_file=None, **settings)
        self.scout_checklist = scout_checklist()
        self.investigator_checklist = investigator_checklist()
        self.blocklist = re.compile(rf"(?<!\w)(?:{blocklist_words})(?!\w)", re.I)


def seed_decoded(
    conn,
    term: str,
    day,
    meaning: str = "too much context",
    handle: str = "ann_h",
    example: str = "i'm a context goblin",
    verdict: str = "rising",
    post_text: str | None = None,
) -> None:
    """A term with one source post, an investigation and a decoding (with one written
    example, based on that post), ready to publish."""
    from slangking import db

    post_id = f"p_{term.replace(' ', '_')}"
    conn.execute(
        "INSERT INTO posts VALUES ('x', ?, 'a1', ?, '2020-01-01', ?, 't', ?, 'c', 'q')",
        (post_id, handle, post_text or example, day.isoformat()),
    )
    db.save_candidate(conn, term, "seen in 3 posts by 3 accounts today. unknown: new", day,
                      [{"platform": "x", "id": post_id}])  # fmt: skip
    db.save_investigation(
        conn, term=term, day=day, verdict=verdict, kind="new_slang", reason="it grows",
        confidence=0.8, recheck_on=None, tool_rounds=2, model="fake", created_at="t",
        signals={
            "posts_per_day": [{"day": day.isoformat(), "x": 5, "bluesky": 1}],
            "web_pages": [{"url": "https://ok.example", "title": "t", "says": "fine",
                           "date": None},
                          {"url": "https://bad.example", "title": "badword page", "says": "",
                           "date": None}],
        },
    )  # fmt: skip
    db.set_status(conn, term, verdict, "it grows", day)
    db.save_decoding(
        conn, term=term, day=day, meaning=meaning, usage="noun", who_uses_it="ML engineers",
        other_senses=[], confidence=0.7, evidence_note="posts", examples=[example],
        example_posts=[f"x:{post_id}"],
        sources=[], posts_read=10, tool_rounds=3, model="fake", created_at="t",
    )  # fmt: skip
