"""Offline stand-ins for X (X_USE_MOCK=true): sample posts and simulated daily volumes.

Volumes are deterministic per (term, day), so running `slangking daily --date ...` across a
range of dates replays a believable lifecycle: quiet -> rising -> mainstream.
"""

import hashlib
import random
from datetime import date, timedelta

from slangking.schemas import Post

_RAW = [
    ("1001", "that fit is lowkey bussin ngl", 1200, 340),
    ("1002", "bro really thought he ate with that take. he's cooked fr", 5400, 900),
    ("1003", "the delulu is strong today but delulu is the solulu", 2300, 410),
    ("1004", "this new album is mid at best, no cap", 800, 95),
    ("1005", "he's just aura farming at this point lmao", 9100, 2100),
    ("1006", "stop glazing that movie it was not that deep", 3100, 260),
    ("1007", "his rizz is unmatched, man pulled with one sentence", 6700, 1500),
    ("1008", "we're so cooked for finals bestie", 4200, 380),
    ("1009", "aura farming on the court again, he knows the cameras are on him", 2800, 520),
    ("1010", "the way she ate and left no crumbs, slay", 7600, 1800),
    ("1011", "it's giving main character energy", 1900, 210),
    ("1012", "that's so mid I can't even glaze it", 650, 40),
]

MOCK_POSTS: list[Post] = [
    Post(id=i, text=t, lang="en", likes=likes, reposts=rp) for i, t, likes, rp in _RAW
]

# Already-mainstream terms: high, flat volume.
_MAINSTREAM = {"rizz", "cooked", "mid", "slay", "no cap", "delulu", "bussin", "it's giving"}

# Emerging terms start growing ~45%/day from their "birth" date. Unlisted terms get a
# pseudo-random birth date derived from their hash.
_ANCHOR = date(2026, 11, 20)
_BIRTHS = {"aura farming": date(2026, 11, 22), "glazing": date(2026, 11, 28)}
_GROWTH, _START, _CAP, _QUIET = 1.45, 8.0, 50_000, 5


def _seed(*parts: object) -> int:
    return int(hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


def _volume(term: str, day: date) -> int:
    rng = random.Random(_seed(term, day))
    if term in _MAINSTREAM:
        return int(5000 * rng.uniform(0.9, 1.1))
    birth = _BIRTHS.get(term) or _ANCHOR + timedelta(days=_seed(term) % 21)
    age = (day - birth).days
    base = _QUIET if age < 0 else min(_START * _GROWTH**age, _CAP)
    return max(0, int(base * rng.uniform(0.9, 1.1)))


def mock_daily_counts(term: str, as_of: date, days: int) -> list[tuple[date, int]]:
    start = as_of - timedelta(days=days)
    return [
        (start + timedelta(days=i), _volume(term, start + timedelta(days=i))) for i in range(days)
    ]
