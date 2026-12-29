"""Fake posts, accounts, replies and web pages that behave like a small slice of AI Twitter,
so we can build without X keys. Plain code only: no LLM is used to make mock data.

Deterministic: the same (platform, day, query) always gives the same posts, so tests are
stable and past days can be replayed with `slangking daily --date`.

Planted on purpose, for the pipeline to find, judge and explain:
- PLANTED_TERMS: invented terms that start on a given day and grow (more posts, more
  distinct accounts, more "what does X mean" questions). Most are rising slang; some are
  traps (a model codename, ML jargon, a term with two meanings).
- FIXED_TERMS: terms with flat daily use that are not rising slang: a typo, a product,
  a mainstream word, one person's catchphrase, a bot campaign, established acronyms.
Each has `expected`: the answer key (what a good Investigator should conclude).
"""

import hashlib
import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from slangking.sources.base import Account, Platform, Post

EPOCH = date(2026, 11, 1)  # planted terms' start days count from here


@dataclass(frozen=True)
class PlantedTerm:
    term: str
    meaning: str
    start: date
    examples: tuple[str, ...]  # "{t}" is replaced by the term
    expected: str  # answer key
    senses: tuple[str, ...] = ()  # set = competing meanings (replies explain either one)
    fizzle_after_days: int | None = None  # set = usage drops after this many days
    mainstream_after_days: int | None = None  # set = explainer pages appear after this
    base_strength: float = 0.01  # share of posts using it on its first day
    initial_adopters: int = 2  # accounts using it on day 1 (viral terms start wide)
    adopters_per_day: int = 2
    adopter_bios: tuple[str, ...] = ()  # set = who uses it (else generic AI bios)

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
        expected="rising: new slang",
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
        expected="rising: new slang",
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
        expected="rising: new slang (too early on its first days)",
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
        expected="too_early: brand new on day 20",
    ),
    PlantedTerm(
        term="agent drip",
        meaning="flashy agent demo polish with nothing underneath",
        start=EPOCH + timedelta(days=3),
        examples=(
            "all {t}, no substance",
            "the demo had serious {t} but it crashed on step two",
        ),
        expected="rising early, then fizzles after ~day 9 (not_rising if judged late)",
        fizzle_after_days=6,
    ),
    PlantedTerm(
        term="yapflation",
        meaning="models getting wordier over time, which inflates token bills",
        start=EPOCH + timedelta(days=2),
        examples=(
            "the {t} is real, the same answer now takes 3x the tokens",
            "{t} hit our API bill hard this month",
            "every model update brings more {t}",
        ),
        expected="rising: viral new slang",
        base_strength=0.05,
        initial_adopters=25,
        adopters_per_day=5,
    ),
    PlantedTerm(
        term="ghost prompt",
        meaning="(two competing meanings, see senses)",
        start=EPOCH + timedelta(days=2),
        examples=(
            "found a {t} hidden in a product page telling agents to buy more",
            "someone hid a {t} in white text on their site",
            "wrote a whole {t} at 3am and never hit enter",
            "my notes app is full of {t}s I never sent",
        ),
        expected="rising, with two competing meanings (expect other_senses, lower confidence)",
        senses=(
            "a hidden prompt planted in a web page to hijack AI agents",
            "a prompt you write and never send",
        ),
        base_strength=0.04,
        initial_adopters=40,
        adopters_per_day=4,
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
        expected="not_rising: a model codename (product or name)",
        base_strength=0.04,
        initial_adopters=20,
        adopters_per_day=4,
        adopter_bios=("testing every new model so you don't have to", "AI news, leaks, evals"),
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
        expected="not_rising: technical jargon from papers",
        base_strength=0.04,
        initial_adopters=40,
        adopters_per_day=4,
        adopter_bios=("PhD student, efficient ML", "research scientist, pruning + sparsity"),
    ),
)
PLANTED_BY_TERM = {t.term: t for t in PLANTED_TERMS}


@dataclass(frozen=True)
class FixedTerm:
    """A term with flat daily use: not rising slang (decoys and established words)."""

    texts: tuple[str, ...]
    per_day: int  # posts per day on X
    questions_per_day: int
    expected: str  # answer key
    author: str | None = None  # None = random accounts; or CATCHPHRASE_AUTHOR / BOT_PREFIX


CATCHPHRASE_AUTHOR = "tensor_tess"  # nearly all uses; a few friends quote her
BOT_PREFIX = "gptcoin_drop"  # brand-new accounts posting identical text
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
CATCHPHRASE_POSTS = (
    "absolutely tensored after that training run",
    "another day, absolutely tensored",
)
BOT_POST = "🚀 $GPTCOIN airdrop is LIVE 🚀 gptcoin to the moon, claim now"

FIXED_TERMS: dict[str, FixedTerm] = {
    "halucinating": FixedTerm(TYPO_POSTS, 60, 0, "not_rising: a typo of 'hallucinating'"),
    "quillmesh": FixedTerm(BRAND_POSTS, 60, 2, "not_rising: a (fictional) product name"),
    "rizz": FixedTerm(MAINSTREAM_POSTS, 1000, 100, "not_rising: already mainstream (charisma)"),
    "absolutely tensored": FixedTerm(
        CATCHPHRASE_POSTS, 8, 0, "not_rising: one person's catchphrase", CATCHPHRASE_AUTHOR
    ),
    "gptcoin": FixedTerm((BOT_POST,), 60, 0, "not_rising: a bot spam campaign", BOT_PREFIX),
    # Established acronyms people still ask about: used a lot, every day, for years.
    "lgtm": FixedTerm(("LGTM, merging it", "lgtm 🚢", "PR looks fine, LGTM"), 300, 150,
                      "not_rising: established acronym (looks good to me)"),
    "sota": FixedTerm(("new SOTA on the leaderboard", "is it SOTA though"), 200, 150,
                      "not_rising: established acronym (state of the art)"),
    "rlhf": FixedTerm(("RLHF made it way too polite", "more RLHF won't fix this"), 150, 150,
                      "not_rising: established jargon"),
    "moe": FixedTerm(("the new MoE only uses 8 experts per token", "MoE inference is tricky"),
                     120, 150, "not_rising: established jargon (mixture of experts)"),
    "yolo run": FixedTerm(("doing a yolo run tonight, no ablations", "the yolo run worked??"),
                          40, 150, "not_rising: established ML slang (years old)"),
}  # fmt: skip
KNOWN_WORDS = ("LGTM", "SOTA", "RLHF", "MoE", "YOLO run")  # asked about in confusion posts
# (Volumes: platform counts are always above what our ~1000-post daily sample sees.)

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
QUESTION_WORDS = ("what does", "why is everyone saying", "who started saying")

# --- Replies --------------------------------------------------------------------------------
EXPLAIN_REPLIES = ("it means {m}", "{t} = {m}", "basically {m} lol", "for the confused: {m}")
ADOPTION_REPLIES = ("stealing this word", "lmao this is me", "ok {t} is my new favorite word")
NOISE_REPLIES = ("lmao", "real", "😂😂", "ok this is funny", "ratio", "same")
TERM_REPLIES: dict[str, tuple[str, ...]] = {
    "rizz": ("rizz is just charisma, it's been around for years", "my nephew says rizz daily"),
    "absolutely tensored": ("tess says this every single day 😂", "lol only tess talks like this"),
    "gptcoin": ("scam, don't click", "reported this account"),
    "halucinating": ("*hallucinating", "typo but we get it"),
    "quillmesh": ("quillmesh is that agent pipeline tool", "we use quillmesh at work"),
    "orca-9": ("orca-9 is Orca Labs' next model, not released yet", "it's a model codename"),
    "sparse grafting": ("it's the technique from that efficient-training paper",
                        "sparse grafting = a pruning method, see the arXiv paper"),
    "lgtm": ("looks good to me. it's been around forever", "LGTM = looks good to me"),
    "sota": ("state of the art", "SOTA = state of the art, old as time"),
    "rlhf": ("reinforcement learning from human feedback", "RLHF, the thing ChatGPT used"),
    "moe": ("mixture of experts", "MoE = mixture of experts, been around for years"),
    "yolo run": ("a big training run without the small tests first", "old ML slang, yolo run"),
}  # fmt: skip

# --- Accounts -------------------------------------------------------------------------------
AI_BIOS = (
    "ML engineer. opinions are my own",
    "building agents at a startup",
    "AI researcher, evals and benchmarks",
    "founder, shipping LLM apps",
    "infra engineer, GPUs go brrr",
    "AI memes and hot takes",
    "data scientist, mostly RAG these days",
    "prompt engineer (yes it's a job)",
)

# Small variations so honest usage isn't word-for-word identical (bots stay identical).
OPENINGS = ("", "ok ", "honestly ", "lmao ", "not gonna lie ")
ENDINGS = ("", " lol", " fr", " ngl", " 😭", " tbh", "!!", " 💀", " again")


def _vary(rng: random.Random, text: str) -> str:
    return f"{rng.choice(OPENINGS)}{text}{rng.choice(ENDINGS)}"


# --- Mock web pages, entities and papers (for lookups.py) ------------------------------------
# web: pages that explain a term. `text` is what the page says it means.
MOCK_WEB_PAGES: dict[str, list[dict]] = {
    "rizz": [
        {"url": "https://dictionary.example/rizz", "title": "Rizz Definition & Meaning",
         "text": "Rizz: romantic charm or charisma; short for charisma.", "date": "2023-09-19"},
        {"url": "https://news.example/what-is-rizz", "title": "What does rizz mean?",
         "text": "Rizz is slang for charm, the ability to attract someone.", "date": "2023-12-04"},
        {"url": "https://wiki.example/rizz", "title": "rizz - Wiktionary",
         "text": "Noun. (slang) Charisma, charm, especially in flirting.", "date": "2022-06-01"},
    ],
    "agent drip": [  # pages about "drip" (fashion): a different meaning
        {"url": "https://style.example/drip", "title": "What does drip mean?",
         "text": "Drip means a stylish, expensive-looking outfit.", "date": "2021-03-02"},
    ],
    "yapflation": [
        {"url": "https://blog.example/yapflation", "title": "Is yapflation real?",
         "text": "A blog post asking whether newer models are wordier ('yapflation').",
         "date": "2026-11-08"},
    ],
    "quillmesh": [
        {"url": "https://quillmesh.example", "title": "Quillmesh: pipelines for AI agents",
         "text": "Product page of Quillmesh, a tool for building agent pipelines.",
         "date": "2025-04-01"},
    ],
    "orca-9": [
        {"url": "https://news.example/orca-9-leak", "title": "Orca Labs' next model leaks",
         "text": "Orca-9 is the codename of Orca Labs' upcoming language model.",
         "date": "2026-11-03"},
    ],
    "halucinating": [
        {"url": "https://wiki.example/hallucination-ai", "title": "Hallucination (AI)",
         "text": "When a model makes things up. ('halucinating' is a common misspelling.)",
         "date": "2023-01-10"},
    ],
    "gptcoin": [
        {"url": "https://security.example/gptcoin-scam", "title": "GPTCOIN airdrop scam",
         "text": "Warning: 'GPTCOIN airdrop' posts from new accounts are a crypto scam.",
         "date": "2026-11-05"},
    ],
    "lgtm": [
        {"url": "https://dictionary.example/lgtm", "title": "LGTM meaning",
         "text": "LGTM: 'looks good to me', used in code review.", "date": "2014-05-02"},
        {"url": "https://wiki.example/lgtm", "title": "LGTM - Wiktionary",
         "text": "Initialism of looks good to me.", "date": "2012-01-01"},
    ],
    "sota": [
        {"url": "https://wiki.example/sota", "title": "State of the art",
         "text": "SOTA: state of the art, the best result so far.", "date": "2015-01-01"},
    ],
    "rlhf": [
        {"url": "https://wiki.example/rlhf", "title": "Reinforcement learning from human feedback",
         "text": "RLHF: training a model with human preference feedback.", "date": "2022-03-01"},
    ],
    "moe": [
        {"url": "https://wiki.example/moe", "title": "Mixture of experts",
         "text": "MoE: a model made of expert sub-networks with a router.", "date": "2017-01-01"},
    ],
    "yolo run": [
        {"url": "https://blog.example/yolo-run", "title": "What is a YOLO run?",
         "text": "A large training run started without small-scale tests first.",
         "date": "2023-06-12"},
    ],
}  # fmt: skip
# entity: Wikipedia / Wikidata-style entries.
MOCK_ENTITIES: dict[str, list[dict]] = {
    "orca-9": [{"label": "Orca-9", "url": "https://wiki.example/Orca-9",
                "description": "large language model developed by Orca Labs (fictional)"}],
    "quillmesh": [{"label": "Quillmesh", "url": "https://wiki.example/Quillmesh",
                   "description": "software product for AI agent pipelines (fictional)"}],
    "rizz": [{"label": "rizz", "url": "https://wiki.example/rizz",
              "description": "English slang word meaning charisma"}],
    "lgtm": [{"label": "LGTM", "url": "https://wiki.example/LGTM",
              "description": "initialism: looks good to me"}],
    "sota": [{"label": "State of the art", "url": "https://wiki.example/State_of_the_art",
              "description": "highest level of development reached at a time"}],
    "rlhf": [{"label": "Reinforcement learning from human feedback",
              "url": "https://wiki.example/RLHF", "description": "machine learning technique"}],
    "moe": [{"label": "Mixture of experts", "url": "https://wiki.example/Mixture_of_experts",
             "description": "machine learning technique"}],
}  # fmt: skip
# arxiv: number of papers mentioning the term.
MOCK_ARXIV_COUNTS: dict[str, int] = {
    "sparse grafting": 40, "orca-9": 1, "rlhf": 3000, "moe": 5000, "sota": 10000,
}  # fmt: skip


def mock_web_pages(term: str, day: date) -> list[dict]:
    """Explainer pages that exist on `day` (planted terms get some when they go mainstream)."""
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


# Google Trends-like search interest (0-100) for words most people already know.
MOCK_TRENDS: dict[str, int] = {
    "rizz": 65, "lgtm": 8, "sota": 6, "rlhf": 5, "moe": 4, "yolo run": 1,
}  # fmt: skip


def mock_trends(term: str, day: date) -> int:
    """Search interest on `day`: known words get a fixed score; a planted term gets none
    until it goes mainstream, then climbs 10 a day from 20."""
    planted = PLANTED_BY_TERM.get(term)
    if planted and planted.mainstream_on():
        days = (day - planted.mainstream_on()).days
        return 0 if days < 0 else min(100, 20 + 10 * days)
    return MOCK_TRENDS.get(term, 0)


def mock_arxiv(term: str) -> dict:
    n = MOCK_ARXIV_COUNTS.get(term, 0)
    papers = [{"id": f"2611.{i:05d}", "title": f"{term.title()} for Efficient Models, part {i}"}
              for i in range(min(n, 5))]  # fmt: skip
    return {"total": n, "papers": papers}


ADJECTIVES = ("quiet", "lazy", "neural", "sparse", "dense", "tiny", "async", "cosmic", "rapid")
NOUNS = ("gradient", "tensor", "kernel", "token", "agent", "prompt", "vector", "cache", "pixel")


class MockSource:
    count_cap = None  # mock counts are exact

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
        rng = random.Random(f"{self.platform}|{day}|user|{handle}")
        posts = []
        for i in range(limit):
            _, text = self._timeline_post(rng, day, decoys=False)
            posts.append(self._post(rng, day, f"user|{handle}|{i}", handle, text))
        return posts

    def count_term(self, term: str, since: date, until: date, questions: bool = False) -> dict:
        term = term.lower().strip()
        out = {}
        d = since
        while d <= until:
            out[d.isoformat()] = self._volume(term, d - timedelta(days=self.lag_days), questions)
            d += timedelta(days=1)
        return out

    def search_term(self, term: str, limit: int, day: date, questions: bool = False) -> list[Post]:
        term = term.lower().strip()
        rng = random.Random(f"{self.platform}|{day}|term|{term}|{questions}")
        eff = day - timedelta(days=self.lag_days)
        n = min(self._volume(term, eff, questions), limit)
        planted, fixed = PLANTED_BY_TERM.get(term), FIXED_TERMS.get(term)
        items: list[tuple[str, str]] = []  # (author, text)
        for _ in range(n):
            if questions:
                items.append((_random_handle(rng), rng.choice(CONFUSION_TEMPLATES).format(t=term)))
            elif planted:
                author = _handle(f"{term}|{rng.randrange(planted.adopters(eff))}")
                items.append((author, _vary(rng, rng.choice(planted.examples).format(t=term))))
            elif fixed:
                if fixed.author == BOT_PREFIX:
                    author = f"{BOT_PREFIX}{rng.randrange(50)}"
                elif fixed.author == CATCHPHRASE_AUTHOR:
                    author = _catchphrase_author(rng)
                else:
                    author = _random_handle(rng)
                text = rng.choice(fixed.texts)
                items.append((author, text if fixed.author else _vary(rng, text)))
        key = f"term|{term}|{questions}"
        return [self._post(rng, day, f"{key}|{i}", a, text) for i, (a, text) in enumerate(items)]

    def replies(self, post_id: str, post_text: str, limit: int, day: date) -> list[Post]:
        rng = random.Random(f"{self.platform}|replies|{post_id}")
        text = post_text.lower()
        asking = any(q in text for q in QUESTION_WORDS)
        planted = next((t for t in PLANTED_TERMS if t.term in text), None)
        fixed = next((t for t in FIXED_TERMS if t in text), None)
        out = []
        for i in range(min(limit, rng.randint(2, 6))):
            roll = rng.random()
            if planted and roll < (0.7 if asking else 0.35):
                meaning = rng.choice(planted.senses or (planted.meaning,))
                reply = rng.choice(EXPLAIN_REPLIES).format(t=planted.term, m=meaning)
            elif planted and roll < 0.6:
                reply = rng.choice(ADOPTION_REPLIES).format(t=planted.term)
            elif fixed and fixed in TERM_REPLIES and roll < 0.6:
                reply = rng.choice(TERM_REPLIES[fixed])
            else:
                reply = rng.choice(NOISE_REPLIES)
            out.append(self._post(rng, day, f"reply|{post_id}|{i}", _random_handle(rng), reply))
        return out

    def user_profile(self, handle: str) -> Account:
        base = handle.removesuffix(".bsky.social")
        rng = random.Random(f"profile|{base}")
        if base == CATCHPHRASE_AUTHOR:
            bio = "ML engineer. absolutely tensored most days"
        elif base.startswith("tess_friend"):
            bio = "grad student, same lab as tess"
        elif base.startswith(BOT_PREFIX):
            bio = "🚀 daily crypto airdrops 🚀 DM for collabs"
        elif base.startswith("mock_"):
            bio = "curated AI account (placeholder)"
        elif base in _ADOPTER_BIOS:
            bio = rng.choice(_ADOPTER_BIOS[base])
        else:
            bio = rng.choice(AI_BIOS)
        followers = 3 if base.startswith(BOT_PREFIX) else int(_digest(base)[:6], 16) % 20_000
        return Account(
            platform=self.platform,
            handle=handle,
            bio=bio,
            followers=followers,
            created_at=_account_created(base),
        )

    # --- helpers ---

    def _volume(self, term: str, day: date, questions: bool) -> int:
        """How many posts use (or ask about) `term` on `day`: the mock's ground truth."""
        planted, fixed = PLANTED_BY_TERM.get(term), FIXED_TERMS.get(term)
        if planted:  # all of X is ~3x our daily sample, so counts stay above what we see
            factor = 1500 if questions else 3000  # volume follows the term's growth
            return round(planted.strength(day) * factor)
        if fixed:
            n = fixed.questions_per_day if questions else fixed.per_day
            return n if self.platform == "x" else n // 3  # Bluesky is smaller
        return 0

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
        if roll < 0.105:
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
            author_created_at=_account_created(handle.removesuffix(".bsky.social")),
            text=text,
            created_at=midnight + timedelta(seconds=rng.randrange(86_400)),
        )


def _catchphrase_author(rng: random.Random) -> str:
    """Tess writes ~75% of uses; 6 friends quote her."""
    return CATCHPHRASE_AUTHOR if rng.random() < 0.75 else f"tess_friend{rng.randrange(6)}"


def _digest(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def _random_handle(rng: random.Random) -> str:
    return f"{rng.choice(ADJECTIVES)}_{rng.choice(NOUNS)}{rng.randrange(100)}"


def _handle(seed: str) -> str:
    """The same seed always gives the same handle (used for a term's adopters)."""
    return _random_handle(random.Random(seed))


# Adopters of terms with special bios (researchers for jargon, model testers for a codename).
_ADOPTER_BIOS: dict[str, tuple[str, ...]] = {
    _handle(f"{t.term}|{i}"): t.adopter_bios
    for t in PLANTED_TERMS
    if t.adopter_bios
    for i in range(300)
}


def _account_created(handle: str) -> datetime:
    n = int(_digest(handle)[:6], 16)
    if handle.startswith(BOT_PREFIX):
        created = EPOCH + timedelta(days=n % 3)  # the bot accounts were made this month
    else:
        created = EPOCH - timedelta(days=200 + n % 2500)  # normal accounts are years old
    return datetime.combine(created, time(), tzinfo=UTC)
