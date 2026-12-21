"""A markdown report on a checklist run, compared with a baseline run (mock data only).

Used for experiments: `slangking checklist-report --baseline data/slangking.mock.db`.
Everything here is read-only analysis. The guide checks below compare signals with knobs
only to show where an agent went against a guide; they never feed back into a decision.
"""

import json
import sqlite3
from collections import Counter, defaultdict

from slangking.scout import same_term
from slangking.sources.mock import FIXED_TERMS, PLANTED_TERMS

ANSWERS = ("yes", "no", "unclear", "skipped")


def answer_key() -> dict[str, str]:
    """Mock answer key: term -> expected outcome text."""
    return {t.term: t.expected for t in PLANTED_TERMS} | {
        k: f.expected for k, f in FIXED_TERMS.items()
    }


def expected_verdict(expected: str) -> str:
    """'rising: new slang' -> 'rising'; 'rising early, then fizzles' -> 'rising'."""
    return expected.split(":")[0].split()[0].strip(",")


def guide_answer(item: str, signals: dict, knobs: dict) -> str | None:
    """What the guide alone would answer for an item ('yes' / 'no'), or None if the item
    has no knob or the signal is missing. For the report only."""
    s, k = signals, knobs
    checks = {
        "novelty": lambda: s["novelty_ratio"] >= k["novelty_min"],
        "repeated": lambda: s["post_count"] >= k["min_posts"],
        "multiple_accounts": lambda: s["distinct_accounts"] >= k["min_accounts"],
        "growth": lambda: (
            s["growth_ratio"] >= k["min_growth_ratio"]  # v2
            if "min_growth_ratio" in k
            else _rising_weeks(s["weekly_mentions"]) >= k["growth_weeks"]  # v1
        ),
        "new_adopters": lambda: s["new_accounts_this_week"] >= k["min_new_accounts"],
        "concentration": lambda: s["top_account_share"] > k["max_top_share"],
        "persistence": lambda: s["active_days"] >= k["min_active_days"],
        "already_mainstream": lambda: s["google_trends_score"] >= k["mainstream_trends"],
    }
    try:
        return "yes" if checks[item]() else "no"
    except (KeyError, TypeError):  # no knob for this item, or the signal wasn't fetched
        return None


def _rising_weeks(weekly: list[int]) -> int:
    """How many of the latest weeks each grew over the week before."""
    n = 0
    for a, b in zip(reversed(weekly[:-1]), reversed(weekly[1:]), strict=True):
        if b <= a:
            break
        n += 1
    return n


def build_report(
    conn: sqlite3.Connection, base: sqlite3.Connection, compare: sqlite3.Connection | None = None
) -> str:
    """compare: an earlier checklist run (e.g. v1), for a publish-day comparison."""
    runs = [_row(r) for r in conn.execute("SELECT * FROM checklist_runs ORDER BY id")]
    scout = [r for r in runs if r["agent"] == "scout"]
    inv = [r for r in runs if r["agent"] == "investigator"]
    out = ["# Checklist run: generated tables", ""]
    out += _versions(runs)
    out += _answer_key_table(conn, base)
    if compare is not None:
        out += _publish_days(conn, base, compare)
    out += _all_terms(conn, base)
    out += _cost(conn, base)
    out += _scout_section(conn, scout)
    out += _item_table("Scout", scout)
    out += _item_table("Investigator", inv)
    out += _against_guides("Scout", [r for r in scout if r["signals"].get("in_table")])
    out += _against_guides("Investigator", inv)
    out += _tool_use(conn, inv)
    out += _cases(inv)
    return "\n".join(out) + "\n"


def trace_jsonl(conn: sqlite3.Connection) -> str:
    rows = [dict(r) for r in conn.execute("SELECT * FROM agent_trace ORDER BY id")]
    return "".join(json.dumps({**r, "content": json.loads(r["content"])}) + "\n" for r in rows)


def jsonl(conn: sqlite3.Connection) -> str:
    rows = [_row(r) for r in conn.execute("SELECT * FROM checklist_runs ORDER BY id")]
    return "".join(json.dumps(r) + "\n" for r in rows)


# --- sections -------------------------------------------------------------------------------


def _versions(runs: list[dict]) -> list[str]:
    seen = sorted(
        {
            (r["agent"], r["checklist_version"], r["knobs_version"], json.dumps(r["knobs"]))
            for r in runs
        }
    )
    lines = ["## Versions", "", "| Agent | Checklist | Knobs | Knob values |", "|---|---|---|---|"]
    lines += [f"| {a} | {c} | {k} | `{v}` |" for a, c, k, v in seen]
    return lines + [""]


def _status(conn: sqlite3.Connection, term: str) -> str:
    row = conn.execute("SELECT status, status_day FROM terms WHERE term = ?", (term,)).fetchone()
    if row is None:
        return "-"
    return f"{row['status']} ({row['status_day'][5:]})" if row["status_day"] else row["status"]


def _match(conn: sqlite3.Connection, key: str) -> list[str]:
    """Terms in a run's DB that are this answer-key term or a name variant of it."""
    return [r[0] for r in conn.execute("SELECT term FROM terms") if same_term(r[0], key)]


def _answer_key_table(conn: sqlite3.Connection, base: sqlite3.Connection) -> list[str]:
    lines = [
        "## Against the answer key",
        "",
        "Status (day of the last status change). `-` = never became a candidate.",
        "",
        "| Term | Expected | Baseline | Checklist run | Right? |",
        "|---|---|---|---|---|",
    ]
    right = total = 0
    for key, expected in answer_key().items():
        old = ", ".join(f"{t}: {_status(base, t)}" for t in _match(base, key)) or "-"
        new_terms = _match(conn, key)
        new = ", ".join(f"{t}: {_status(conn, t)}" for t in new_terms) or "-"
        want = expected_verdict(expected)
        got = {_status(conn, t).split()[0] for t in new_terms}
        if want == "rising":
            ok = "published" in got or "rising" in got
        elif want == "not_rising":
            ok = "not_rising" in got or not new_terms  # never a candidate also avoids a mistake
        else:
            ok = not (got & {"published", "rising", "not_rising"})
        right, total = right + ok, total + 1
        lines.append(f"| {key} | {expected} | {old} | {new} | {'yes' if ok else '**no**'} |")
    return lines + [
        "",
        f"**{right} of {total} right.** (Never a candidate counts as right for a"
        " not_rising trap, and as right for vibe fork, which starts on day 21.)",
        "",
    ]


def _publish_days(
    conn: sqlite3.Connection, base: sqlite3.Connection, compare: sqlite3.Connection
) -> list[str]:
    """First publish day of each answer-key term expected to rise, in the three runs."""
    runs = (("baseline", base), ("earlier checklist run", compare), ("this run", conn))
    lines = [
        "## First publish day: baseline vs the earlier checklist run vs this run",
        "",
        "| Term | " + " | ".join(name for name, _ in runs) + " |",
        "|---|---|---|---|",
    ]
    for key, expected in answer_key().items():
        if expected_verdict(expected) != "rising":
            continue
        cells = []
        for _, c in runs:
            days = [
                r[0]
                for t in _match(c, key)
                for r in c.execute("SELECT MIN(day) FROM publications WHERE term = ?", (t,))
                if r[0]
            ]
            cells.append(min(days)[5:] if days else "-")
        lines.append(f"| {key} | " + " | ".join(cells) + " |")
    return lines + [""]


def _all_terms(conn: sqlite3.Connection, base: sqlite3.Connection) -> list[str]:
    lines = [
        "## Every term the checklist run judged",
        "",
        "| Term | First seen | Verdicts (day: verdict, confidence) | Final | Baseline final |",
        "|---|---|---|---|---|",
    ]
    by_term = defaultdict(list)
    for r in conn.execute("SELECT term, day, verdict, confidence FROM investigations ORDER BY id"):
        by_term[r["term"]].append(f"{r['day'][5:]}: {r['verdict']} {r['confidence']:.2f}")
    for r in conn.execute("SELECT term, first_seen FROM terms ORDER BY first_seen, term"):
        lines.append(
            f"| {r['term']} | {r['first_seen'][5:]} | {'; '.join(by_term[r['term']])} "
            f"| {_status(conn, r['term'])} | {_status(base, r['term'])} |"
        )
    gone = [
        r[0]
        for r in base.execute("SELECT term FROM terms ORDER BY term")
        if not conn.execute("SELECT 1 FROM terms WHERE term = ?", (r[0],)).fetchone()
    ]
    lines += ["", f"In the baseline but never a candidate here: {', '.join(gone) or 'none'}.", ""]
    counts = {
        name: Counter(r[0] for r in c.execute("SELECT status FROM terms"))
        for name, c in (("checklist run", conn), ("baseline", base))
    }
    for name, c in counts.items():
        lines.append(
            f"- {name}: {sum(c.values())} terms, "
            + ", ".join(f"{v} {k}" for k, v in sorted(c.items()))
        )
    return lines + [""]


def _cost(conn: sqlite3.Connection, base: sqlite3.Connection) -> list[str]:
    sql = (
        "SELECT purpose, COUNT(*) c, SUM(input_tokens) i, SUM(output_tokens) o FROM llm_calls"
        " GROUP BY purpose"
    )
    old = {r["purpose"]: r for r in base.execute(sql)}
    new = {r["purpose"]: r for r in conn.execute(sql)}
    lines = [
        "## LLM calls and tokens (Haiku 5.5)",
        "",
        "| Step | Calls (base → run) | Input tokens | Output tokens |",
        "|---|---|---|---|",
    ]
    totals = [0, 0, 0, 0, 0, 0]
    for p in sorted(set(old) | set(new)):
        o, n = old.get(p), new.get(p)
        vals = [
            o["c"] if o else 0,
            n["c"] if n else 0,
            o["i"] if o else 0,
            n["i"] if n else 0,
            o["o"] if o else 0,
            n["o"] if n else 0,
        ]
        totals = [a + b for a, b in zip(totals, vals, strict=True)]
        lines.append(
            f"| {p} | {vals[0]} → {vals[1]} | {vals[2]:,} → {vals[3]:,} "
            f"| {vals[4]:,} → {vals[5]:,} |"
        )
    t = totals
    lines.append(f"| **total** | {t[0]} → {t[1]} | {t[2]:,} → {t[3]:,} | {t[4]:,} → {t[5]:,} |")
    return lines + [""]


def _scout_section(conn: sqlite3.Connection, scout: list[dict]) -> list[str]:
    lines = [
        "## Scout per day",
        "",
        "| Day | Terms picked | candidate | not_candidate | not in phrase table "
        "| Planted terms in the posts but not a candidate |",
        "|---|---|---|---|---|---|",
    ]
    by_day = defaultdict(list)
    for r in scout:
        by_day[r["day"]].append(r)
    for day in sorted(by_day):
        rows = by_day[day]
        texts = " ".join(
            t[0].lower()
            for t in conn.execute(
                "SELECT text FROM posts WHERE collected_on = ? AND community NOT IN"
                " ('investigator', 'decoder')",
                (day,),
            )
        )
        present = {t.term for t in PLANTED_TERMS if t.term in texts}
        cands = {r["term"] for r in rows if r["verdict"] == "candidate"}
        missed = sorted(p for p in present if not any(same_term(p, c) for c in cands))
        rejected = sum(r["verdict"] == "not_candidate" for r in rows)
        outside = sum(not r["signals"].get("in_table") for r in rows)
        lines.append(
            f"| {day[5:]} | {len(rows)} | {len(cands)} | {rejected} | {outside} "
            f"| {', '.join(missed) or '-'} |"
        )
    lines += [
        "",
        "### Every term the Scout marked not_candidate",
        "",
        "| Day | Term | Signals | Reason |",
        "|---|---|---|---|",
    ]
    for r in scout:
        if r["verdict"] == "not_candidate":
            s = r["signals"]
            sig = (
                f"novelty {s['novelty_ratio']}, {s['post_count']} posts, "
                f"{s['distinct_accounts']} accounts"
            )
            lines.append(f"| {r['day'][5:]} | {r['term']} | {sig} | {r['answers']['reason']} |")
    return lines + [""]


def _item_table(agent: str, runs: list[dict]) -> list[str]:
    if not runs:
        return []
    items = [k for k in runs[0]["answers"] if f"{k}_evidence" in runs[0]["answers"]]
    lines = [
        f"## {agent}: how each item was answered ({len(runs)} checklists)",
        "",
        "| Item | " + " | ".join(ANSWERS) + " |",
        "|---|" + "---|" * len(ANSWERS),
    ]
    for item in items:
        c = Counter(r["answers"][item] for r in runs)
        lines.append(f"| {item} | " + " | ".join(str(c[a]) for a in ANSWERS) + " |")
    other = [r for r in runs if r["answers"].get("other", "").strip()]
    lines += ["", f"`other` filled in {len(other)} of {len(runs)} times."]
    lines += [f"- {r['day'][5:]} {r['term']}: {r['answers']['other']}" for r in other[:15]]
    return lines + [""]


def _against_guides(agent: str, runs: list[dict]) -> list[str]:
    """Where the agent's yes/no differs from what the guide alone would say."""
    rows, checked = [], 0
    for r in runs:
        for item in r["answers"]:
            guide = guide_answer(item, r["signals"], r["knobs"])
            answer = r["answers"].get(item)
            if guide is None or answer not in ("yes", "no"):
                continue
            checked += 1
            if answer != guide:
                ev = r["answers"].get(f"{item}_evidence", "")
                rows.append(
                    f"| {r['day'][5:]} | {r['term']} | {item} | {guide} | {answer} "
                    f"| {r['verdict']} | {ev} |"
                )
    lines = [
        f"## {agent}: answers that went against the guide",
        "",
        f"{len(rows)} of {checked} yes/no answers on items with a knob and a known signal"
        " differ from what the guide alone would say.",
    ]
    if rows:
        lines += [
            "",
            "| Day | Term | Item | Guide says | Agent said | Verdict | Evidence |",
            "|---|---|---|---|---|---|---|",
            *rows,
        ]
    return lines + [""]


def _tool_use(conn: sqlite3.Connection, inv: list[dict]) -> list[str]:
    calls = defaultdict(list)
    for r in conn.execute(
        "SELECT term, day, tool FROM agent_tool_calls WHERE agent = 'investigator' ORDER BY id"
    ):
        if r["tool"] != "RisingVerdict":
            calls[(r["term"], r["day"])].append(r["tool"])
    tool_counts = Counter(t for ts in calls.values() for t in ts)
    lines = [
        "## Investigator: tools",
        "",
        "Calls per tool: " + ", ".join(f"{t} {n}" for t, n in tool_counts.most_common()) + ".",
        "",
        "| Day | Term | Tools called | Items skipped | Answered yes/no without its signal |",
        "|---|---|---|---|---|",
    ]
    for r in inv:
        a = r["answers"]
        items = [k for k in a if f"{k}_evidence" in a]
        skipped = [k for k in items if a[k] == "skipped"]
        signal_items = {
            "growth": "weekly_mentions",
            "new_adopters": "new_accounts_this_week",
            "concentration": "top_account_share",
            "persistence": "active_days",
            "already_mainstream": "google_trends_score",
            "asked_about": "question_post_count",
        }
        blind = [
            k
            for k, s in signal_items.items()
            if a.get(k) in ("yes", "no") and s not in r["signals"]
        ]
        tools = ", ".join(calls[(r["term"], r["day"])])
        lines.append(
            f"| {r['day'][5:]} | {r['term']} | {tools} | {', '.join(skipped) or '-'} "
            f"| {', '.join(blind) or '-'} |"
        )
    return lines + [""]


def _cases(inv: list[dict]) -> list[str]:
    lines = ["## Every Investigator checklist in full", ""]
    for r in inv:
        a = r["answers"]
        lines += [
            f"### {r['term']} — {r['day']}: {a['verdict']} ({a['kind']}), "
            f"confidence {a['confidence']}",
            "",
            f"Reason: {a['reason']}",
            "",
            "| Item | Answer | Evidence |",
            "|---|---|---|",
        ]
        for k in a:
            if f"{k}_evidence" in a:
                lines.append(f"| {k} | {a[k]} | {a[f'{k}_evidence']} |")
        sig = {k: v for k, v in r["signals"].items() if not isinstance(v, (list, dict))}
        lines += [
            "",
            f"Other: {a.get('other') or '-'}",
            "",
            f"Scalar signals: `{json.dumps(sig)}`",
            f"Weekly mentions: `{r['signals'].get('weekly_mentions')}`",
            "",
        ]
    return lines


def _row(r: sqlite3.Row) -> dict:
    return {**dict(r), **{k: json.loads(r[k]) for k in ("knobs", "signals", "answers")}}
