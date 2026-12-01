"""Fake posts that behave like a small slice of AI Twitter, so we can build without X keys.

Deterministic: the same (platform, day, query) always gives the same posts, so tests are
stable and past days can be replayed with `slangking collect --date`.

Planted on purpose, for later stages to find or reject:
- PLANTED_TERMS: invented slang that starts on a given day and grows (more posts, more
  distinct authors, more "what does X mean" questions). `meaning` is the ground truth.
  One of them ("agent drip") rises and then dies, so it should end up discarded.
- Decoys the Skeptic should reject: a typo, a brand name, one person's catchphrase,
  a bot campaign, and a term that is already mainstream.
"""

import hashlib
import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from slangking.sources.base import Platform, Post

EPOCH = date(2026, 11, 1)  # planted terms' start days count from here


@dataclass(frozen=True)
class PlantedTerm:
    term: str
    meaning: str
    start: date
    examples: tuple[str, ...]  # "{t}" is replaced by the term
    fizzle_after_days: int | None = None  # set = usage drops after this many days
    mainstream_after_days: int | None = None  # set = an explainer appears after this many days

    def strength(self, day: date) -> float:
        """Chance that one post uses this term on `day`. Grows 25% a day, capped at 15%."""
        days = (day - self.start).days
        if days < 0:
            return 0.0
        s = min(0.15, 0.01 * 1.25**days)
        if self.fizzle_after_days is not None and days > self.fizzle_after_days:
            s *= 0.6 ** (days - self.fizzle_after_days)
        return s

    def mainstream_on(self) -> date | None:
        if self.mainstream_after_days is None:
            return None
        return self.start + timedelta(days=self.mainstream_after_days)

    def adopters(self, day: date) -> int:
        """How many different accounts use the term by `day` (spread grows over time)."""
        return min(200, 2 + 2 * max(0, (day - self.start).days))


PLANTED_TERMS = (
    PlantedTerm(
        term="context goblin",
        meaning="someone who stuffs far too much text into a model's context window",
        start=EPOCH,
        examples=(
            "I'm a total context goblin, pasted the whole repo into the prompt again",
            "the {t} in me wants to dump all 400 docs into one call",
            "not me being a {t} at 2am with a 900k token prompt",
        ),
        mainstream_after_days=22,
    ),
    PlantedTerm(
        term="evalbaiting",
        meaning="tuning a model or demo to look good on a benchmark just for hype",
        start=EPOCH + timedelta(days=5),
        examples=(
            "this launch is pure {t}, wait for independent numbers",
            "{t} season again, every chart starts at 80%",
            "stop {t} and show me real user tasks",
        ),
        mainstream_after_days=20,
    ),
    PlantedTerm(
        term="sloptimize",
        meaning="to tune content to please algorithms or models instead of people",
        start=EPOCH + timedelta(days=12),
        examples=(
            "they {t}d the whole blog for AI search and now nobody reads it",
            "please don't {t} your README, humans read it too",
            "the urge to {t} every tweet for engagement is real",
        ),
        mainstream_after_days=18,
    ),
    PlantedTerm(
        term="vibe fork",
        meaning="cloning a project and changing its style without real improvements",
        start=EPOCH + timedelta(days=20),
        examples=(
            "that new agent framework is just a {t} of the old one",
            "did a quick {t} of the starter repo, new colors same bugs",
            "every week there's another {t} of the same chat UI",
        ),
    ),
    PlantedTerm(
        term="agent drip",
        meaning="flashy agent demo polish with nothing underneath",
        start=EPOCH + timedelta(days=3),
        examples=(
            "all {t}, no substance",
            "the demo had serious {t} but it crashed on step two",
        ),
        fizzle_after_days=6,
    ),
)

# --- Decoys -----------------------------------------------------------------------------
TYPO_POSTS = (
    "the model keeps halucinating function names",
    "why is it halucinating citations again",
)
BRAND_POSTS = (
    "just tried Quillmesh for my agent pipeline, pretty smooth",
    "Quillmesh shipped a new eval dashboard today",
)
MAINSTREAM_POSTS = (
    "the rizz on this model launch video is unreal",
    "zero rizz in this README but the code is great",
)
CATCHPHRASE_AUTHOR = "tensor_tess"  # only this one account ever says it
CATCHPHRASE_POSTS = (
    "absolutely tensored after that training run",
    "another day, absolutely tensored",
)
BOT_PREFIX = "gptcoin_drop"  # brand-new accounts posting identical text
BOT_POST = "🚀 $GPTCOIN airdrop is LIVE 🚀 gptcoin to the moon, claim now"

# --- Ordinary posts ---------------------------------------------------------------------
OPENERS = ("", "hot take:", "ok but", "genuinely curious:", "thread:", "lol")
TOPICS = (
    "long context is great until you get the bill",
    "evals are the real moat",
    "spent the weekend reading papers, brain is full",
    "fine-tuning a small model beat the big one on our task",
    "agents still fall over on step five of anything real",
    "the new open weights release is surprisingly good",
    "prompt caching cut our costs in half",
    "everyone is building a coding agent this month",
    "retrieval is still 80% of the work",
    "benchmarks are saturated, we need harder ones",
)
CONFUSION_TEMPLATES = (
    'what does "{t}" mean? seeing it everywhere',
    "why is everyone saying {t} all of a sudden",
    'who started saying "{t}"?? my whole timeline is doing it',
    "ok what does {t} mean, asking for a friend",
)
KNOWN_WORDS = ("LGTM", "SOTA", "RLHF", "MoE", "YOLO run")  # already-known words people ask about

# --- For the Investigator's tools: term searches and replies --------------------------------
PLANTED_BY_TERM = {t.term: t for t in PLANTED_TERMS}
# decoy term -> (post texts, posts per day, fixed author or BOT_PREFIX or None = random)
DECOYS: dict[str, tuple[tuple[str, ...], int, str | None]] = {
    "halucinating": (TYPO_POSTS, 4, None),
    "quillmesh": (BRAND_POSTS, 6, None),
    "rizz": (MAINSTREAM_POSTS, 1000, None),
    "absolutely tensored": (CATCHPHRASE_POSTS, 2, CATCHPHRASE_AUTHOR),
    "gptcoin": ((BOT_POST,), 30, BOT_PREFIX),
}
DECOY_NOTES = {  # answer key for decoys
    "halucinating": "decoy: a typo of 'hallucinating'",
    "quillmesh": "decoy: a (fictional) product name",
    "rizz": "decoy: already mainstream (charisma)",
    "absolutely tensored": "decoy: one person's catchphrase",
    "gptcoin": "decoy: a bot spam campaign",
}
EXPLAIN_REPLIES = ("it means {m}", "{t} = {m}", "basically {m} lol", "for the confused: {m}")
NOISE_REPLIES = ("lmao", "this is me", "real", "😂😂", "ok this is funny", "ratio")

# Small variations so honest usage isn't word-for-word identical (bots stay identical).
OPENINGS = ("", "ok ", "honestly ", "lmao ", "not gonna lie ")
ENDINGS = ("", " lol", " fr", " ngl", " 😭", " tbh", "!!", " 💀", " again")


def _vary(rng: random.Random, text: str) -> str:
    return f"{rng.choice(OPENINGS)}{text}{rng.choice(ENDINGS)}"


ADJECTIVES = ("quiet", "lazy", "neural", "sparse", "dense", "tiny", "async", "cosmic", "rapid")
NOUNS = ("gradient", "tensor", "kernel", "token", "agent", "prompt", "vector", "cache", "pixel")


class MockSource:
    def __init__(self, platform: Platform = "x"):
        self.platform = platform
        self.lag_days = 3 if platform == "bluesky" else 0  # slang reaches Bluesky later

    def search(self, query: str, limit: int, day: date) -> list[Post]:
        rng = random.Random(f"{self.platform}|{day}|search|{query}")
        is_confusion = any(word in query.lower() for word in ("mean", "saying"))
        posts = []
        for i in range(limit):
            if is_confusion:
                handle, text = self._confusion_post(rng, day)
            else:
                handle, text = self._timeline_post(rng, day, decoys=True)
            posts.append(self._post(rng, day, f"search|{query}|{i}", handle, text))
        return posts

    def user_posts(self, handle: str, limit: int, day: date) -> list[Post]:
        # Curated accounts are early adopters: they use terms 3 days before everyone else.
        rng = random.Random(f"{self.platform}|{day}|user|{handle}")
        early = day + timedelta(days=3)
        posts = []
        for i in range(limit):
            _, text = self._timeline_post(rng, early, decoys=False)
            posts.append(self._post(rng, day, f"user|{handle}|{i}", handle, text))
        return posts

    def search_term(self, term: str, limit: int, day: date, questions: bool = False) -> list[Post]:
        term = term.lower().strip()
        rng = random.Random(f"{self.platform}|{day}|term|{term}|{questions}")
        eff = day - timedelta(days=self.lag_days)
        planted = PLANTED_BY_TERM.get(term)
        known = term in DECOYS or term in (w.lower() for w in KNOWN_WORDS)
        items: list[tuple[str, str]] = []  # (author, text)

        if questions:
            n = int(planted.strength(eff) * 100) if planted else (3 if known else 0)
            for _ in range(min(n, limit)):
                items.append((_random_handle(rng), rng.choice(CONFUSION_TEMPLATES).format(t=term)))
        elif planted:
            n = round(planted.strength(eff) * 300)  # volume follows the term's growth
            for _ in range(min(n, limit)):
                author = _handle(f"{term}|{rng.randrange(planted.adopters(eff))}")
                items.append((author, _vary(rng, rng.choice(planted.examples).format(t=term))))
        elif term in DECOYS:
            texts, n, who = DECOYS[term]
            for _ in range(min(n, limit)):
                if who == BOT_PREFIX:
                    author = f"{BOT_PREFIX}{rng.randrange(50)}"
                else:
                    author = who or _random_handle(rng)
                items.append((author, rng.choice(texts)))

        key = f"term|{term}|{questions}"
        return [self._post(rng, day, f"{key}|{i}", a, text) for i, (a, text) in enumerate(items)]

    def replies(self, post_id: str, post_text: str, limit: int, day: date) -> list[Post]:
        rng = random.Random(f"{self.platform}|replies|{post_id}")
        text = post_text.lower()
        planted = next((t for t in PLANTED_TERMS if t.term in text), None)
        out = []
        for i in range(min(limit, rng.randint(2, 6))):
            if planted and rng.random() < 0.4:
                reply = rng.choice(EXPLAIN_REPLIES).format(t=planted.term, m=planted.meaning)
            elif "tensored" in text and rng.random() < 0.5:
                reply = "tess says this every single day 😂"
            elif "rizz" in text and rng.random() < 0.4:
                reply = "rizz is just charisma, it's been around for years"
            else:
                reply = rng.choice(NOISE_REPLIES)
            out.append(self._post(rng, day, f"reply|{post_id}|{i}", _random_handle(rng), reply))
        return out

    # --- helpers ---

    def _timeline_post(self, rng: random.Random, day: date, decoys: bool) -> tuple[str, str]:
        day -= timedelta(days=self.lag_days)
        for t in PLANTED_TERMS:
            if rng.random() < t.strength(day):
                author = _handle(f"{t.term}|{rng.randrange(t.adopters(day))}")
                return author, _vary(rng, rng.choice(t.examples).format(t=t.term))
        roll = rng.random() if decoys else 1.0
        if roll < 0.03:
            return _random_handle(rng), rng.choice(TYPO_POSTS)
        if roll < 0.06:
            return _random_handle(rng), rng.choice(BRAND_POSTS)
        if roll < 0.08:
            return _random_handle(rng), rng.choice(MAINSTREAM_POSTS)
        if roll < 0.10:
            return f"{BOT_PREFIX}{rng.randrange(50)}", BOT_POST
        if roll < 0.11:
            return CATCHPHRASE_AUTHOR, rng.choice(CATCHPHRASE_POSTS)
        return _random_handle(rng), f"{rng.choice(OPENERS)} {rng.choice(TOPICS)}".strip()

    def _confusion_post(self, rng: random.Random, day: date) -> tuple[str, str]:
        day -= timedelta(days=self.lag_days)
        words = [t.term for t in PLANTED_TERMS] + ["rizz", *KNOWN_WORDS]
        weights = [t.strength(day) * 8 for t in PLANTED_TERMS] + [0.3] + [0.5] * len(KNOWN_WORDS)
        word = rng.choices(words, weights)[0]
        return _random_handle(rng), rng.choice(CONFUSION_TEMPLATES).format(t=word)

    def _post(self, rng: random.Random, day: date, key: str, handle: str, text: str) -> Post:
        if self.platform == "bluesky":
            handle = f"{handle}.bsky.social"
        midnight = datetime.combine(day, time(), tzinfo=UTC)
        return Post(
            platform=self.platform,
            id=_digest(f"{self.platform}|{day}|{key}")[:16],
            author_id=_digest(handle)[:12],
            author_handle=handle,
            author_created_at=_account_created(handle, day),
            text=text,
            created_at=midnight + timedelta(seconds=rng.randrange(86_400)),
        )


def _digest(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def _random_handle(rng: random.Random) -> str:
    return f"{rng.choice(ADJECTIVES)}_{rng.choice(NOUNS)}{rng.randrange(100)}"


def _handle(seed: str) -> str:
    """The same seed always gives the same handle (used for a term's adopters)."""
    return _random_handle(random.Random(seed))


def _account_created(handle: str, day: date) -> datetime:
    n = int(_digest(handle)[:6], 16)
    if handle.startswith(BOT_PREFIX):
        created = day - timedelta(days=1 + n % 3)  # bot accounts are days old
    else:
        created = EPOCH - timedelta(days=200 + n % 2500)  # normal accounts are years old
    return datetime.combine(created, time(), tzinfo=UTC)
