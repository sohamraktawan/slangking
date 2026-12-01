"""The Verifier's mandatory checks: plain code, always first, no LLM, no budget.
If either is fatal, the term is rejected at once and no tool is called.
"""

import re
from collections import Counter

from slangking.investigator_tools import is_question
from slangking.schemas import Check


def moderation_check(
    term: str, meaning: str, example_texts: list[str], blocklist: re.Pattern
) -> Check:
    """The word list on the term, the claimed meaning and the example posts. A hit is fatal."""
    fields = {"term": term, "claimed meaning": meaning}
    fields |= {f"example post {i}": text for i, text in enumerate(example_texts, 1)}
    hits = [name for name, text in fields.items() if blocklist.search(text)]
    checked = f"checked {len(fields)} texts (term, meaning, {len(example_texts)} examples)"
    return Check(
        name="moderation_check",
        measured=len(hits),
        threshold="any word-list match is fatal",
        # Which field matched, never the matched word itself.
        evidence=[f"word-list match in {h}" for h in hits] or [checked],
        effect="fatal" if hits else "ok",
    )


def is_curated_timeline(post: dict) -> bool:
    """Collected from one of our curated accounts' timelines (labelled "@handle")."""
    return str(post.get("query", "")).startswith("@")


def searched_uses(posts: list[dict]) -> list[dict]:
    """Posts that USE the term and were found by searches (not questions about it, and not
    our curated accounts' timelines, which we oversample by design)."""
    return [p for p in posts if not is_question(p["text"]) and not is_curated_timeline(p)]


def outside_accounts(posts: list[dict]) -> int:
    """Accounts outside our curated list that use the term (for the evidence gate)."""
    return len({p["author_handle"] for p in searched_uses(posts)})


def account_concentration(posts: list[dict], max_top3: float) -> Check:
    """Share of the term's searched usage posts written by the top 3 accounts.

    Our curated accounts' timelines are left out: we read ~66 posts a day from each of them,
    so they would always be the top 3. Measured value only: who those accounts are never
    leaves this function.
    """
    uses = searched_uses(posts)
    skipped = sum(1 for p in posts if is_curated_timeline(p) and not is_question(p["text"]))
    if not uses:
        return Check(
            name="account_concentration",
            measured=1.0,
            threshold=f"top-3 share > {max_top3:.0%} is fatal",
            evidence=[f"0 searched usage posts ({skipped} from curated timelines not counted)"],
            effect="fatal",
        )
    authors = Counter(p["author_handle"] for p in uses)
    top3 = sum(n for _, n in authors.most_common(3))
    share = top3 / len(uses)
    top_handles = {a for a, _ in authors.most_common(3)}
    sample = [f"{p['platform']}:{p['id']}" for p in uses if p["author_handle"] in top_handles]
    return Check(
        name="account_concentration",
        measured=round(share, 3),
        threshold=f"top-3 share > {max_top3:.0%} is fatal",
        evidence=[
            f"{len(uses)} searched usage posts from {len(authors)} accounts; top 3 wrote {top3}"
            f" ({skipped} posts from curated timelines not counted)"
        ]
        + sample[:5],
        effect="fatal" if share > max_top3 else "ok",
    )
