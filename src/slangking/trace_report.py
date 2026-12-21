"""One term's full story as markdown, from agent_trace: what each agent saw, thought and did.

Used by `slangking trace --term X`. Read-only. In order:
Up to the day it was decided (first published, else the last verdict):
Scout batches that picked the term (its phrase-table row, the posts with it, the Scout's
thinking and checklist answer) -> safety -> each Investigator run (thinking, every tool call
with its full result, the checklist answer) -> Decoder -> publish.
System prompts are long and the same every run: each distinct one is printed once, at the end.
"""

import json
import sqlite3

from slangking import db
from slangking.scout import normalize

MAX_POST_LINES = 15  # posts shown per Scout batch (the trace keeps them all)


def term_story(conn: sqlite3.Connection, term: str) -> str:
    row = db.term_row(conn, term)
    if row is None:
        return f"# {term}\n\nNever a candidate in this run.\n"
    prompts: dict[str, int] = {}  # system prompt -> its number in the appendix
    out = [
        f"# {term}",
        "",
        f"Final status: **{row['status']}** (day {row['status_day'] or '-'}). "
        f"First seen {row['first_seen']}, last seen {row['last_seen']}.",
        "",
        _timeline(conn, term),
        "",
    ]
    days = _days(conn, term)
    last = _decided_on(conn, term) or days[-1]
    for day in [d for d in days if d <= last]:
        out += [f"## {day}", ""]
        out += _scout(conn, term, day, prompts)
        out += _agent(conn, "investigator", term, day, prompts)
        out += _agent(conn, "decoder", term, day, prompts)
        sql = "SELECT 1 FROM publications WHERE term = ? AND day = ?"
        if conn.execute(sql, (term, day)).fetchone():
            out += ["### Published", "", f"On the word list for {day}.", ""]
    later = [d for d in days if d > last]
    if later:
        out += [f"## After {last}", "", f"Decided on {last}. On {len(later)} later days "
                f"({later[0]} to {later[-1]}) the Scout still saw it; those steps are in "
                "the timeline above and in agent_trace, not repeated here.", ""]  # fmt: skip
    out += _safety(conn, term)
    out += ["## Appendix: system prompts", ""]
    for text, n in prompts.items():
        out += [f"### System prompt {n}", "", "```text", text, "```", ""]
    return "\n".join(out)


def _decided_on(conn: sqlite3.Connection, term: str) -> str | None:
    """The day the story ends: first published, else the last Investigator verdict."""
    for sql in ("SELECT MIN(day) FROM publications WHERE term = ?",
                "SELECT MAX(day) FROM investigations WHERE term = ?"):  # fmt: skip
        if day := conn.execute(sql, (term,)).fetchone()[0]:
            return day
    return None


def _days(conn: sqlite3.Connection, term: str) -> list[str]:
    """Days anything happened to the term: Scout picked it, or an agent ran on it."""
    days = {r[0] for r in conn.execute("SELECT day FROM checklist_runs WHERE term=?", (term,))}
    days |= {r[0] for r in conn.execute("SELECT day FROM agent_trace WHERE term=?", (term,))}
    return sorted(days)


def _timeline(conn: sqlite3.Connection, term: str) -> str:
    lines = ["| Day | Agent | Verdict | Confidence |", "|---|---|---|---|"]
    for r in conn.execute(
        "SELECT day, agent, verdict, confidence FROM checklist_runs WHERE term=? ORDER BY id",
        (term,),
    ):
        lines.append(f"| {r['day']} | {r['agent']} | {r['verdict']} | {r['confidence']} |")
    for r in conn.execute("SELECT day FROM publications WHERE term=? ORDER BY day", (term,)):
        lines.append(f"| {r['day']} | publish | published | |")
    return "\n".join(lines)


def _system(text: str, prompts: dict[str, int]) -> str:
    n = prompts.setdefault(text, len(prompts) + 1)
    return f"System prompt: see *System prompt {n}* in the appendix."


def _scout(conn: sqlite3.Connection, term: str, day: str, prompts: dict) -> list[str]:
    out = []
    run_ids = [r[0] for r in conn.execute(
        "SELECT DISTINCT run_id FROM agent_trace WHERE agent='scout' AND day=? ORDER BY id", (day,)
    )]  # fmt: skip
    for run_id in run_ids:
        steps = {s["kind"]: s["content"] for s in db.traces(conn, run_id)}
        answer = steps.get("answer") or {"terms": []}
        picked = [t for t in answer["terms"] if normalize(t["term"]) == term]
        if not picked:
            continue
        prompt = steps["prompt"]
        table, posts = prompt.split("\n\nPosts:\n", 1)
        rows = [line for line in table.splitlines()[1:] if term in line.lower()]
        hits = [line for line in posts.splitlines() if term in line.lower()]
        out += [
            f"### Scout ({run_id})",
            "",
            _system(steps["system"], prompts),
            "",
            f"The batch had {len(posts.splitlines())} posts and "
            f"{len(table.splitlines()) - 1} phrase-table rows. Rows with the term:",
            "",
            "```text",
            *(rows or ["(not in the phrase table: the Scout spotted it in the posts)"]),
            "```",
            "",
            f"Posts with the term ({len(hits)}, first {MAX_POST_LINES}):",
            "",
            "```text",
            *hits[:MAX_POST_LINES],
            "```",
            "",
            "**Thinking (summary from the API):**",
            "",
            _quote(steps.get("thinking") or "(none returned)"),
            "",
            "**Its answer for this term:**",
            "",
            *_answer_table(picked[0]),
            "",
            f"Other terms it picked in this batch: "
            f"{', '.join(t['term'] for t in answer['terms'] if t not in picked) or 'none'}.",
            "",
        ]
    return out


def _agent(conn: sqlite3.Connection, agent: str, term: str, day: str, prompts: dict) -> list[str]:
    steps = db.traces(conn, f"{agent}:{day}:{term}")
    if not steps:
        return []
    out = [f"### {agent.title()}", ""]
    turn = 0
    for s in steps:
        kind, c = s["kind"], s["content"]
        if kind == "system":
            out += [_system(c, prompts), ""]
        elif kind == "prompt":
            out += ["**First message (what code tells it up front):**", "", _quote(c), ""]
        elif kind == "thinking":
            turn += 1
            out += [f"**Turn {turn}, thinking (summary from the API):**", "", _quote(c), ""]
        elif kind == "text":
            out += ["**It wrote:**", "", _quote(c), ""]
        elif kind == "tool_call":
            out += [f"**Calls `{c['tool']}`** with `{json.dumps(c['args'])}`", ""]
        elif kind == "tool_result":
            out += [f"<details><summary>Result of {c['tool']}</summary>", "", "```text",
                    c["result"], "```", "", "</details>", ""]  # fmt: skip
        elif kind == "answer":
            out += ["**Final answer:**", "", *_answer_table(c["args"]), ""]
        elif kind == "forced":
            out += ["**It stopped without answering, so one more call asked for the answer.**",
                    "", _quote(c["thinking"] or "(no thinking returned)"), ""]  # fmt: skip
            out += [*_answer_table(c["answer"] or {}), ""]
    return out


def _answer_table(a: dict) -> list[str]:
    """Checklist items as a table, then the remaining fields."""
    lines = ["| Item | Answer | Evidence |", "|---|---|---|"]
    items = [k for k in a if f"{k}_evidence" in a]
    lines += [f"| {k} | {a[k]} | {_cell(a[f'{k}_evidence'])} |" for k in items]
    rest = {k: v for k, v in a.items() if k not in items and not k.endswith("_evidence")}
    lines += ["", *[f"- **{k}:** {v}" for k, v in rest.items()]]
    return lines


def _safety(conn: sqlite3.Connection, term: str) -> list[str]:
    rows = conn.execute(
        "SELECT unsafe, category, reason, checked_by FROM safety_checks WHERE term=?", (term,)
    ).fetchall()
    out = ["## Safety checks", ""]
    out += [f"- {'unsafe' if r['unsafe'] else 'safe'} ({r['category']}, by {r['checked_by']}): "
            f"{r['reason']}" for r in rows] or ["- none"]  # fmt: skip
    return out + [""]


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _quote(text: str) -> str:
    return "\n".join(f"> {line}" for line in str(text).splitlines() or [""])
