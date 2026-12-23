"""Publish (plain code): put decoded terms on the day's published word list.

Each published term gets a snapshot of everything we know (the website shows exactly
this): the meaning and examples from the Decoder, why the Scout picked it, the
Investigator's verdict and the numbers behind it, and the web pages found.

Safety rule: nothing public may contain a word from the word list. If the meaning (or any
other public text) does, the term is blocked like the safety filter would: logged in
`safety_checks` and removed from every public table. Dirty example posts and web pages are
just left out. No real post is published: examples are sentences the Decoder wrote (based
on posts it read, checked not to copy them), so no author can be found by searching them.

Later the Lifecycle Manager will add its own updates to these daily lists.
"""

import re
import sqlite3
from datetime import UTC, date, datetime

from slangking import db


def publish_term(conn: sqlite3.Connection, term: str, day: date, blocklist: re.Pattern) -> str:
    """Returns "published", "removed" (word list hit) or "not decoded"."""
    row = db.term_row(conn, term)
    dec = db.latest_decoding(conn, term)
    inv = db.latest_investigation(conn, term)
    if row is None or dec is None or inv is None:
        return "not decoded"

    public_text = [term, dec["meaning"], dec["usage"], dec["who_uses_it"], *dec["other_senses"],
                   dec["evidence_note"], row["scout_reason"], inv["reason"]]  # fmt: skip
    if any(blocklist.search(t) for t in public_text):
        db.log_safety_check(conn, term, True, "other", "public text matched the word list",
                            "blocklist", datetime.now(UTC).isoformat())  # fmt: skip
        db.remove_term(conn, term)
        return "removed"

    signals = dict(inv["signals"])
    signals["web_pages"] = [
        p for p in signals.get("web_pages", [])
        if not blocklist.search(f"{p['title']} {p['says']}")
    ]  # fmt: skip
    snapshot = {
        "term": term,
        "first_seen": row["first_seen"],
        "scout_reason": row["scout_reason"],
        "meaning": dec["meaning"],
        "usage": dec["usage"],
        "who_uses_it": dec["who_uses_it"],
        "other_senses": dec["other_senses"],
        "confidence": dec["confidence"],
        "evidence_note": dec["evidence_note"],
        "examples": [t for t in dec["examples"] if not blocklist.search(t)],
        "sources": dec["sources"],
        "investigation": {k: inv[k] for k in ("day", "verdict", "kind", "reason", "confidence")},
        "signals": signals,
    }
    db.save_publication(conn, day, term, snapshot)
    db.set_status(conn, term, "published", dec["meaning"], day)
    return "published"
