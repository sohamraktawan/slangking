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
    base_strength: float = 0.01  # share of posts using it on its first day
    initial_adopters: int = 2  # accounts using it on day 1 (viral terms start wide)
    adopters_per_day: int = 2
    decoy: str | None = None  # set = not real rising slang; the answer key says why

    def strength(self, day: date) -> float:
        """Chance that one post uses this term on `day`. Grows 25% a day, capped at 15%."""
        days = (day - self.start).days
        if days < 0:
            return 0.0
        s = min(0.15, self.base_strength * 1.25**days)
        if self.fizzle_after_days is not None and days > self.fizzle_after_days:
            s *= 0.6 ** (days - self.fizzle_after_days)
        return s

    def mainstream_on(self) -> date | None:
        if self.mainstream_after_days is None:
            return None
        return self.start + timedelta(days=self.mainstream_after_days)

    def adopters(self, day: date) -> int:
        """How many different accounts use the term by `day` (spread grows over time)."""
        days = max(0, (day - self.start).days)
        return min(300, self.initial_adopters + self.adopters_per_day * days)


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
    # --- Verifier test cases (Stage 5) ---
    PlantedTerm(
        term="yapflation",
        meaning="models getting wordier over time, which inflates token bills",
        start=EPOCH + timedelta(days=2),
        examples=(
            "the {t} is real, the same answer now takes 3x the tokens",
            "{t} hit our API bill hard this month",
            "every model update brings more {t}",
        ),
        base_strength=0.05,
        initial_adopters=25,  # viral: wide spread from day 1, so concentration is low
        adopters_per_day=5,
    ),
    PlantedTerm(
        term="ghost prompt",
        meaning="(two competing meanings: a hidden prompt planted in a web page to hijack AI"
        " agents, or a prompt you write and never send)",
        start=EPOCH + timedelta(days=2),
        examples=(
            "found a {t} hidden in a product page telling agents to buy more",
            "someone hid a {t} in white text on their site",
            "wrote a whole {t} at 3am and never hit enter",
            "my notes app is full of {t}s I never sent",
        ),
        base_strength=0.04,
        initial_adopters=40,  # widely discussed, so the meaning check is what decides
        adopters_per_day=4,
        decoy="decoy: two competing meanings (expect disputed)",
    ),
    PlantedTerm(
        term="orca-9",
        meaning="codename of an unreleased AI model (fictional)",
        start=EPOCH + timedelta(days=1),
        examples=(
            "{t} benchmarks leaked and they look wild",
            "is {t} the model behind the new assistant?",
            "everyone is testing {t} in the arena today",
        ),
        base_strength=0.04,
        initial_adopters=20,
        adopters_per_day=4,
        decoy="decoy: a model codename (expect reject via entity_lookup)",
    ),
    PlantedTerm(
        term="sparse grafting",
        meaning="a machine-learning technique (fictional)",
        start=EPOCH + timedelta(days=1),
        examples=(
            "tried {t} on our 7B model, nice speedup",
            "new paper on {t} just dropped",
            "{t} beats LoRA on our evals",
        ),
        base_strength=0.04,
        initial_adopters=40,  # many researchers discuss it: low concentration
        adopters_per_day=4,
        decoy="decoy: technical jargon (expect reject via arxiv_search)",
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
CATCHPHRASE_AUTHOR = "tensor_tess"  # nearly all uses; a few friends quote her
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


# --- Mock lookups for the Verifier's tools ------------------------------------------------
# web_search: explainer pages (url, title, text, date). The Verifier's LLM step decides
# whether each page describes the claimed meaning; only those count.
MOCK_WEB_PAGES: dict[str, list[dict]] = {
    "rizz": [
        {"url": "https://dictionary.example/rizz", "title": "Rizz Definition & Meaning",
         "text": "Rizz: romantic charm or charisma; short for charisma.", "date": "2023-09-19"},
        {"url": "https://news.example/what-is-rizz", "title": "What does rizz mean?",
         "text": "Rizz is slang for charm, the ability to attract someone.", "date": "2023-12-04"},
        {"url": "https://wiki.example/rizz", "title": "rizz - Wiktionary",
         "text": "Noun. (slang) Charisma, charm, especially in flirting.", "date": "2022-06-01"},
    ],
    "agent drip": [  # pages about "drip" (fashion), a different meaning: must not count
        {"url": "https://style.example/drip", "title": "What does drip mean?",
         "text": "Drip means a stylish, expensive-looking outfit.", "date": "2021-03-02"},
        {"url": "https://dictionary.example/drip", "title": "Drip slang",
         "text": "Drip: fashionable clothes and accessories.", "date": "2020-11-20"},
    ],
    "yapflation": [
        {"url": "https://blog.example/yapflation", "title": "Is yapflation real?",
         "text": "Users say newer models are wordier, raising token costs ('yapflation').",
         "date": "2026-11-08"},
    ],
}  # fmt: skip
# entity_lookup: Wikipedia / Wikidata-style entries.
MOCK_ENTITIES: dict[str, list[dict]] = {
    "orca-9": [{"label": "Orca-9", "url": "https://wiki.example/Orca-9",
                "description": "large language model developed by Orca Labs (fictional)"}],
    "quillmesh": [{"label": "Quillmesh", "url": "https://wiki.example/Quillmesh",
                   "description": "software product for AI agent pipelines (fictional)"}],
    "rizz": [{"label": "rizz", "url": "https://wiki.example/rizz",
              "description": "English slang word meaning charisma"}],
}  # fmt: skip
# arxiv_search: number of papers mentioning the term.
MOCK_ARXIV_COUNTS: dict[str, int] = {"sparse grafting": 40, "orca-9": 1}


def mock_web_pages(term: str, day: date) -> list[dict]:
    """Explainer pages that exist on `day` (planted terms get one when they go mainstream)."""
    pages = [p for p in MOCK_WEB_PAGES.get(term, []) if p["date"] <= day.isoformat()]
    planted = PLANTED_BY_TERM.get(term)
    if planted and planted.mainstream_on() and day >= planted.mainstream_on():
        for i, site in enumerate(("news", "dictionary", "explainers")):
            pages.append({
                "url": f"https://{site}.example/{term.replace(' ', '-')}",
                "title": f"What does '{term}' mean?",
                "text": f"'{term}' means {planted.meaning}.",
                "date": (planted.mainstream_on() + timedelta(days=i)).isoformat(),
            })  # fmt: skip
    return pages


def mock_arxiv(term: str) -> dict:
    n = MOCK_ARXIV_COUNTS.get(term, 0)
    papers = [{"id": f"2611.{i:05d}", "title": f"{term.title()} for Efficient Models, part {i}"}
              for i in range(min(n, 5))]  # fmt: skip
    return {"total": n, "papers": papers}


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
                elif who == CATCHPHRASE_AUTHOR:
                    author = _catchphrase_author(rng)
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
        if roll < 0.125:
            return _catchphrase_author(rng), rng.choice(CATCHPHRASE_POSTS)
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


def _catchphrase_author(rng: random.Random) -> str:
    """Tess writes ~75% of uses; 6 friends quote her. High top-3 concentration."""
    return CATCHPHRASE_AUTHOR if rng.random() < 0.75 else f"tess_friend{rng.randrange(6)}"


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
