"""The Scout's signals: numbers computed in code BEFORE the Scout reads the posts.

Every 1-3 word phrase in today's posts gets:
- post_count:        today's posts that contain it
- distinct_accounts: how many accounts wrote those posts
- novelty_ratio:     its share of our posts this week ÷ its share in the 4 weeks before.
                     12 = twelve times more common than before. None = no older posts yet.

Only our own collected sample is used (not posts the agents fetched), so the numbers are
free. Phrases are matched as whole words: "context goblin" is a phrase of
"my context goblin era", "goblin" is one too.
"""

import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta

from slangking import db

WEEK_DAYS = 7
BEFORE_DAYS = 28  # "before" = the 4 weeks before this week

# Where each signal comes from, shown in the Scout's prompt next to the checklist item.
SIGNAL_SOURCES = {
    "novelty_ratio": "phrase table",
    "post_count": "phrase table",
    "distinct_accounts": "phrase table",
}

STOPWORDS = frozenset(
    "a an the and or but if then so of to in on at by for with from as is are was were be been"
    " it its this that these those i me my we our you your he she they them their his her"
    " not no yes do does did done have has had will would can could should just about into"
    " out up down over again all any some more most very too also than what which who whom"
    " why how when where there here am im i'm it's don't dont lol ok okay"
    " get got one new now still really like".split()
)
_JUNK = re.compile(r"https?://\S+|www\.\S+|@\w[\w.]*|#\w+")  # URLs, handles, hashtags
_WORD = re.compile(r"[a-z0-9][a-z0-9'\-]*")


def phrases(text: str) -> set[str]:
    """Every 1-3 word phrase in a post, lowercased. Skips URLs, handles, hashtags, bare
    numbers, and phrases that start or end with a stopword."""
    words = _WORD.findall(_JUNK.sub(" ", text.lower().replace("$", " ")))
    out = set()
    for n in (1, 2, 3):
        for i in range(len(words) - n + 1):
            gram = words[i : i + n]
            if gram[0] in STOPWORDS or gram[-1] in STOPWORDS:
                continue
            if any(w.isdigit() for w in gram):
                continue
            out.add(" ".join(gram))
    return out


@dataclass
class PhraseSignals:
    phrase: str
    post_count: int
    distinct_accounts: int
    novelty_ratio: float | None

    def as_dict(self) -> dict:
        return {"novelty_ratio": self.novelty_ratio, "post_count": self.post_count,
                "distinct_accounts": self.distinct_accounts}  # fmt: skip

    def line(self) -> str:
        novelty = "no history" if self.novelty_ratio is None else f"{self.novelty_ratio:g}x"
        return (f"{self.phrase}: novelty {novelty}, {self.post_count} posts, "
                f"{self.distinct_accounts} accounts")  # fmt: skip


class PhraseStats:
    """Phrase counts for one day: today, this week and the 4 weeks before."""

    def __init__(self, conn: sqlite3.Connection, day: date, posts_today: list[dict]):
        self.today_posts: Counter[str] = Counter()
        self.today_authors: dict[str, set[str]] = {}
        for p in posts_today:
            for ph in phrases(p["text"]):
                self.today_posts[ph] += 1
                self.today_authors.setdefault(ph, set()).add(p["author_handle"])
        week_start = day - timedelta(days=WEEK_DAYS - 1)
        before_start = week_start - timedelta(days=BEFORE_DAYS)
        self.week, self.week_total = _doc_counts(conn, week_start, day)
        self.before, self.before_total = _doc_counts(
            conn, before_start, week_start - timedelta(days=1)
        )

    def get(self, phrase: str) -> PhraseSignals:
        return PhraseSignals(
            phrase,
            self.today_posts[phrase],
            len(self.today_authors.get(phrase, ())),
            self.novelty(phrase),
        )

    def novelty(self, phrase: str) -> float | None:
        """Share this week ÷ share before. +1 on the older count avoids dividing by zero
        (a phrase never seen before gets a high but finite ratio)."""
        if not self.before_total or not self.week_total:
            return None
        week_share = self.week[phrase] / self.week_total
        before_share = (self.before[phrase] + 1) / self.before_total
        return round(week_share / before_share, 1)

    def table(self, texts: list[str], size: int) -> list[PhraseSignals]:
        """The `size` most novel phrases that appear in `texts` (one Scout batch). Without
        history, the most widely used. The cap keeps the prompt small (a cost limit)."""
        candidates = set().union(*(phrases(t) for t in texts)) if texts else set()
        rows = [self.get(ph) for ph in candidates]
        rows.sort(key=lambda r: (r.novelty_ratio or 0, r.distinct_accounts, r.post_count),
                  reverse=True)  # fmt: skip
        return rows[:size]


def _doc_counts(conn: sqlite3.Connection, start: date, end: date) -> tuple[Counter, int]:
    """In how many of our posts collected from `start` to `end` each phrase appears."""
    counts: Counter[str] = Counter()
    texts = db.sample_texts_between(conn, start, end)
    for text in texts:
        counts.update(phrases(text))
    return counts, len(texts)
