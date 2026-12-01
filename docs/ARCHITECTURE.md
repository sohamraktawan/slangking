# SlangKing Architecture

How SlangKing is built today (Stage 5, part 1: the Skeptic). For *what* it should do and *why*, see
[`DESIGN.md`](DESIGN.md). This document explains *how* the code does it.

**Status:** Stages 0–4 and the Skeptic (Stage 5, part 1) are built and run end to end on
**mock data**. Real X and Bluesky clients, scoring, the Hunter, the lifecycle and evals are
not built yet; see
[What's not built yet](#whats-not-built-yet).

---

## 1. The big picture

```
                         config/communities.yaml
                                   │
 ┌──────────────────────── daily: `slangking daily` (one LangGraph graph) ─────────────────────────┐
 │                                                                                                  │
 │   collect ──────────► scout ──────────► safety ──────────► review ───────────────► END           │
 │   plain code          1 LLM step        word list +        debate per new term:    │
 │   reads ~1000 posts   finds candidate   1 LLM check        Investigator ⇄ Skeptic  │
 │   within budgets      terms             per day            (two agents, ≤3 rounds) │
 │      │                  │                  │                  │                    │
 └──────┼──────────────────┼──────────────────┼──────────────────┼────────────────────┘
        ▼                  ▼                  ▼                  ▼
     posts              terms            safety_checks       investigations, reviews
     api_usage          term_posts       (never public)      mainstream_checks, term_posts
        └──────────────────────────── SQLite ─────────────────────────────┘
                                         │  read-only
                                         ▼
                         FastAPI (`slangking serve`) ──► web page in the browser
```

One run of `slangking daily` does everything for one day. The web server is separate and
only **reads** the database.

---

## 2. Design principles (and where they show up)

| Principle | What it means in the code |
|---|---|
| **Not everything is an agent** | Collector and safety word list are plain code; the Scout is a single LLM call; only the Investigator and the Skeptic are agents (they choose tools and decide when to stop). |
| **Model-agnostic** | Only `llm.py` knows about providers. Everything else calls `get_chat_model()`. Switching Claude / OpenAI / local is one setting. |
| **Cost first** | Haiku by default, every LLM call logged with tokens, every post read logged with cost, hard caps at several levels ([section 8](#8-cost-controls)). |
| **Never trust the LLM where code can check** | Scout terms must appear in the posts they cite; example posts are chosen by number from posts actually read; mainstream sources must be real search results; safety fails closed; an unreadable Skeptic verdict never passes a term. |
| **Safety before anything public** | Unsafe terms never enter the `terms` table; example posts must pass the word list; the API is read-only and exposes no handles. |
| **Mock first** | A deterministic fake X/Bluesky with planted slang and decoys, so the whole pipeline can be built and measured without paying for X. |
| **Small, explainable code** | No frameworks beyond LangGraph/LangChain/FastAPI; the agent loop is built by hand, not with a prebuilt helper. |

---

## 3. Modules

```
src/slangking/
├── config.py              settings from .env (pydantic-settings)
├── llm.py                 the only file that knows about LLM providers
├── db.py                  SQLite: schema, all queries
├── communities.py         loads config/communities.yaml
├── sources/
│   ├── base.py            Post model + Source interface (what any source must offer)
│   └── mock.py            deterministic fake X/Bluesky with planted slang + decoys
├── budget.py              BudgetGuard: the one gate for every post read (caps + usage log)
├── collector.py           Stage 1: daily collection (plain code)
├── schemas.py             Pydantic shapes the LLM must answer in
├── prompts.py             system prompts
├── scout.py               Stage 2: candidate terms (one LLM step)
├── safety.py              Stage 2: word list + LLM safety check
├── agent_loop.py          Stage 3/5: the hand-built LangGraph agent loop both agents use
├── investigator_tools.py  Stage 3: the Investigator's tools + evidence/budget tracker
├── investigator.py        Stage 3: the Investigator agent
├── skeptic_tools.py       Stage 5: the Skeptic's tools (author stats, usage, Bluesky, mainstream)
├── skeptic.py             Stage 5: the Skeptic agent
├── review.py              Stage 5: the Investigator ⇄ Skeptic debate (a graph of two agents)
├── mainstream.py          Stage 5: mainstream checkers (mock + Anthropic web search)
├── graph.py               the daily LangGraph graph that connects the stages
├── api.py                 Stage 4: FastAPI, read-only JSON API
├── web/index.html         Stage 4: the web page (plain HTML + JS)
└── cli.py                 every command (`uv run slangking --help`)
```

Dependencies point one way: `cli` and `graph` use everything; the stage modules use `db`,
`llm`, `budget`, `schemas`, `prompts`; `db` and `llm` use nothing of ours except `config`
and the `Post` model.

---

## 4. Sources and the budget gate

### The `Source` interface (`sources/base.py`)
Any class with these methods can be a source. Mock and (future) real clients look the
same to the rest of the code, so swapping mock for real changes no pipeline code.

| Method | Used by | Returns |
|---|---|---|
| `search(query, limit, day)` | Collector | posts matching a community query |
| `user_posts(handle, limit, day)` | Collector | posts by a curated account |
| `search_term(term, limit, day, questions)` | Investigator | posts containing a term (or asking about it) |
| `replies(post_id, post_text, limit, day)` | Investigator | replies to a post |

### `BudgetGuard` (`budget.py`)
Wraps a source. **Every** post read goes through `BudgetGuard._fetch`:

```
request(limit) → shrink to what's left of today's platform cap → call source → log to api_usage
```

- Per-platform hard daily cap (`X_DAILY_POST_CAP`, `BLUESKY_DAILY_POST_CAP`).
- Every call logged: day, platform, community, endpoint, query, posts returned, estimated cost.
- Because remaining budget is computed from the log, re-running a day spends nothing extra.

### Collector (`collector.py`, plain code)
For each community in `config/communities.yaml`: remaining budget = daily budget − already
read today; split evenly across its X accounts, X queries and Bluesky queries; save posts
(duplicates skipped by primary key). Two budget levels: per community (YAML) and per
platform (the guard), and the stricter one wins.

---

## 5. The daily graph (`graph.py`)

A LangGraph `StateGraph` with four nodes in a fixed order:

```
START → collect → scout → safety → review → END
```

- **State (`DailyState`)**: a dict passed from node to node. Each node returns only the keys
  it changes (`collected`, `candidates`, `kept`, `blocked`, `reviewed`); LangGraph merges
  them in.
- **Runtime context (`Context`)**: things every node needs but that aren't data of this run:
  DB connection, settings, LLMs, sources, word list. Passed once with
  `graph.invoke({"day": d}, context=ctx)` and read in nodes as `runtime.context`. Tests pass
  fakes here, which is how the whole graph is tested without network or cost.

### scout (`scout.py`): one structured LLM step
1. Load the day's posts; group identical texts (each text is sent once, but every post with
   that text still counts, e.g. 50 bot accounts posting the same line).
2. Send numbered batches (`[12] text`) of `SCOUT_BATCH_SIZE` to the LLM with
   `with_structured_output(ScoutOutput, method="json_schema")`.
3. Plain-code checks on the answer: normalize terms; **hallucination guard** (keep only cited
   posts that really contain the term); skip blocked terms; **same-term merge** ("tensored" /
   "absolutely tensored" filed under one name; known names win, then the longer name); keep the
   top `MAX_CANDIDATES_PER_DAY` by distinct authors.

### safety (`safety.py`): two layers
1. **Word list** (`config/blocklist.txt`, LDNOOBW English, CC-BY-4.0): whole-word,
   case-insensitive regex. A hit blocks the term without any LLM call.
2. **One LLM call per day** for new terms that pass the list (catches new coded terms a list
   can't know). Missing verdict = blocked (**fails closed**); failed call = decide nothing today.

Every verdict goes to `safety_checks` (training data for a future fine-tuned safety model).
Only safe terms are saved to `terms`; example posts matching the word list are never linked.

### review: runs the debate for each term with enough evidence
Terms in `kept` that haven't been reviewed yet **and pass the evidence gate** (plain code):
seen on at least `REVIEW_MIN_DAYS` (3) days by at least `REVIEW_MIN_ACCOUNTS` (5) accounts,
up to `MAX_REVIEWS_PER_DAY`. Without the gate the Skeptic judged every term on day 1, when
real rising slang always has only 2–3 accounts, and rejected all planted terms as "one
person's catchphrase" (a rejection is final). Terms below the gate show as "waiting for
evidence". See
[section 6](#6-the-agents-investigator--skeptic). Re-checking known terms over time will be
the Hunter's job (later in Stage 5).

---

## 6. The agents: Investigator ⇄ Skeptic

Two agents, one loop. Both run the same small hand-built LangGraph graph
(`agent_loop.py`); they differ only in prompt, tools and conclude step:

```
START → agent ──should_continue?──yes──► tools (ToolNode) ──┐
          ▲            │ no                                  │
          └────────────┼─────────────────────────────────────┘
                       ▼
                    conclude → END
```

| Part | What it does |
|---|---|
| **State** | `term`, `messages` (with the `add_messages` reducer: nodes *append* messages), `rounds`, `result` (from conclude) |
| **agent** | The LLM with tools bound (`llm.bind_tools(tools)`). Replies with tool calls, or a note when done. Default effort (real decisions). |
| **should_continue** | Plain code: loop only if the LLM asked for tools **and** post budget **and** rounds remain. The LLM chooses *what* to look at; code enforces the *limits*. |
| **tools** | LangGraph's `ToolNode` runs the requested tools (in parallel threads) and appends results. Tools share a **lock**: one SQLite connection must not be used by two threads at once (this crashed in a real run; there is a regression test). |
| **conclude** | One structured call at low effort; agent-specific (below). |

Every tool result shows the remaining post budget, so the agents can pace themselves.

### Investigator (`investigator.py`, `investigator_tools.py`): what does the term mean?

| Tool | Source | Costs budget |
|---|---|---|
| `get_history(term)` | DB: first/last seen, days, accounts, earlier investigation | no |
| `search_stored_posts(term, kind, limit)` | DB, all collected days; `kind="usage"` or `"questions"`; skips posts already seen | yes |
| `search_bluesky(term, questions)` | Bluesky via `BudgetGuard` (posts saved to DB) | yes |
| `get_replies(post_id)` | Bluesky via `BudgetGuard`; X replies refused (no X budget for the Investigator yet) | yes |

Conclude → `Investigation`: meaning, usage, example numbers, confidence 0–1, evidence note,
over the numbered list of posts actually read. No posts read → no conclusion (the LLM is
not allowed to guess). In a debate it can be re-run with the Skeptic's objection and its
own previous answer in its first message.

### Skeptic (`skeptic.py`, `skeptic_tools.py`): try to prove it wrong

Different tools from the Investigator's, on purpose, so it brings independent evidence.
Stats are plain code and return numbers only, never author handles.

| Tool | Checks for | Source | Cost |
|---|---|---|---|
| `get_author_info(term)` | one person, bots, spam: accounts, top account's share, share of accounts < 30 days old, share of identical texts | DB | free |
| `count_usage(term)` | growth: uses per day for 14 days next to the day's sample size | DB | free |
| `search_bluesky(term)` | spreading to other platforms? | Bluesky via `BudgetGuard` | post budget |
| `check_mainstream(term)` | already mainstream? | `MainstreamChecker` (below) | web: paid; max once per term per review |

Conclude → `SkepticVerdict`: `pass`; `reject` with a reason (`typo`, `brand_or_name`,
`one_person`, `bot_or_spam`, `already_mainstream`, `not_slang`, `no_agreed_meaning`); or
`challenge` with an objection about the meaning. Code makes verdicts consistent (a
rejection always has a reason, a challenge always says what to check).

### The debate (`review.py`): a graph whose nodes are whole agents

```
START → investigate → skeptic → route?
            ▲                     ├─ pass ──────────────► END (passed)
            │                     ├─ reject ────────────► END (rejected)
            └── challenge, round < 3 (objection) ◄──────┘
                                  └─ challenge at round 3 ► END (unresolved)
```

"Each agent is a subgraph; one main graph connects them": the daily graph's `review` node
runs this graph, whose nodes each run an agent's own graph. The route is plain code. Every
verdict is saved in `reviews` (one row per round), so the whole debate is shown on the page
and kept for evals. An unreadable verdict counts as a challenge, so it can never pass a term.

`slangking review "<term>"` and `slangking investigate "<term>"` stream every step: which
tool, which arguments, what came back.

### Mainstream check (`mainstream.py`)

`MainstreamChecker.lookup(term, day) -> (MainstreamResult, searches)`, chosen by
`MAINSTREAM_CHECKER`:
- **mock** (default): rizz and established acronyms are mainstream; planted terms become
  mainstream on a set date (later: lead time in mock mode).
- **web**: one Claude call with Anthropic's server-side web search (`web_search_20250305`),
  restricted to credible domains in `config/mainstream_domains.txt`. Mainstream = a
  dictionary entry or a news explainer; Urban Dictionary / Know Your Meme alone are only
  early signs. Only Anthropic-specific code on the Skeptic's path; the Skeptic agent itself
  stays model-agnostic.

Why these choices (measured on 2026-12-01):
- The basic tool version cited real search results; the dynamic-filtering version
  (`web_search_20260209`) answered once with a URL it said came "from memory".
- Some news sites block Anthropic's crawler (BBC, The Guardian, NYT, The Verge, Wired, …);
  the API rejects any `allowed_domains` list containing one.
- **Code checks the sources:** only URLs that really came back in the search results are
  kept; "mainstream" with no real source is downgraded to "not shown to be mainstream".
- Real lookups: rizz → mainstream (Merriam-Webster, Cambridge, NPR, …, earliest explainer
  2023-12-04); context goblin → not mainstream; LGTM → mainstream (Dictionary.com,
  Wiktionary). About 14–17K input tokens + 1 search each, roughly $0.012 per lookup.

Lookups are cached in `mainstream_checks` for `MAINSTREAM_CACHE_DAYS`, and the Skeptic is
told to call the check only after the free checks pass.

---

## 7. Data model (SQLite, `db.py`)

| Table | Written by | Holds | Public? |
|---|---|---|---|
| `posts` | collector, investigator tools | raw posts (incl. author handles) | **no** |
| `api_usage` | BudgetGuard | one row per source call: posts read, est. cost | no |
| `llm_calls` | every LLM call | purpose, model, latency, input/output tokens | no |
| `safety_checks` | safety | every verdict (safe or not), by word list or model | **no** |
| `terms` | safety node | candidate terms that passed safety: first/last seen, scout reason | yes |
| `term_posts` | safety, investigator | links term → example posts (word-list clean only) | yes (text only) |
| `investigations` | investigator | meaning, usage, confidence, evidence note, example post keys (one row per debate round) | yes |
| `reviews` | debate | one row per Skeptic verdict: round, decision, reason, explanation, objection, outcome | yes (outcome, reasons) |
| `mainstream_checks` | mainstream checker | lookup cache: mainstream, earliest date, source URLs, summary, paid searches | no |

- Plain SQL with `?` placeholders and portable features (`ON CONFLICT`, `LOWER() LIKE`),
  so moving to Postgres is mostly a driver swap.
- Schema is `CREATE TABLE IF NOT EXISTS`; no migrations yet (local DBs are rebuildable).
- Mock runs use `data/slangking.mock.db`, real runs `data/slangking.db`, so fake data never
  mixes with real data.

---

## 8. Cost controls

Layers, from outside in:

| Layer | Setting / mechanism |
|---|---|
| X spend | `X_DAILY_POST_CAP` hard cap in `BudgetGuard`; per-community `daily_post_budget`; `X_COST_PER_POST` for spend estimates; the agents read **no X** for now |
| Web search | the most expensive item ($10 per 1,000 searches + ~15K tokens): `MAINSTREAM_MAX_SEARCHES=1`, 7-day cache, called only after the free checks, max once per term per review; `mock` checker by default |
| Re-runs | budgets computed from the usage log, so a second run on the same day reads 0 posts |
| Model | `claude-haiku-5-5` by default (`gpt-4.1-mini` for OpenAI) |
| Thinking tokens | Scout, safety and conclude run at `effort: low`; the agent at default |
| Output format | `json_schema` structured output (about half the tokens of `function_calling` in our test) |
| Scout input | identical texts sent once; short `[n]` numbers instead of ids |
| Evidence gate | no debate (and no LLM cost) until `REVIEW_MIN_DAYS` / `REVIEW_MIN_ACCOUNTS` are met |
| Agents | `INVESTIGATOR_POSTS_PER_TERM`, `INVESTIGATOR_MAX_ROUNDS`, `SKEPTIC_POSTS_PER_TERM`, `SKEPTIC_MAX_ROUNDS`, `MAX_DEBATE_ROUNDS`, `MAX_REVIEWS_PER_DAY`, only new terms |
| Visibility | every LLM call's tokens in `llm_calls`; every read in `api_usage`; `slangking usage` |

Measured on mock data (Haiku 5.5): scout + safety + investigations for 10 days cost about
**$0.016**; a full Investigator ⇄ Skeptic debate costs about **$0.003–0.008 per term**
(1–2 rounds); one web mainstream lookup about **$0.012**.

---

## 9. Safety and privacy

- **Terms:** word list, then an LLM check; unsafe terms stay only in `safety_checks`.
- **Example posts:** must pass the word list before being linked or saved as examples.
- **API:** read-only connection (`mode=ro`); response models list exactly which fields go
  out; no author handles (counts only); blocked terms are unreachable (404).
- **Agents:** the Skeptic's author stats are numbers only; handles never reach its prompt.
- **Web page:** all text inserted with `textContent`, never `innerHTML`, so post text can
  never run as code (XSS).
- **Secrets:** API keys only in `.env` (gitignored); `.env.example` documents every setting.

---

## 10. The LLM layer (`llm.py`)

- `get_chat_model(settings, effort=None)`: Anthropic, OpenAI, or `local` (any
  OpenAI-compatible server such as Ollama, LM Studio, llama.cpp, via `LLM_BASE_URL`).
  `effort` is Anthropic-only and ignored elsewhere.
- `ask_structured(llm, Schema, system, user)`: structured output plus token usage and
  latency, used by scout, safety and conclude.
- Per-task model override: `SAFETY_LLM_PROVIDER` / `SAFETY_LLM_MODEL` (planned: a fine-tuned
  small model for safety, trained on `safety_checks`).
- `temperature` is not configurable: Haiku 5.5 rejects non-default values.

---

## 11. The mock world (`sources/mock.py`)

Deterministic: the same (platform, day, query) always gives the same posts, so tests are
stable and any day can be replayed with `--date`.

- **Planted rising terms** (context goblin, evalbaiting, sloptimize, vibe fork) start on set
  days and grow in posts, distinct authors and "what does X mean" questions. Each has a
  ground-truth `meaning` (the answer key shown by `slangking investigations`).
- **A fizzler** (agent drip) rises, then dies.
- **Decoys** for the future Skeptic: a typo, a fictional brand, one person's catchphrase,
  a bot campaign of days-old accounts, an already-mainstream word.
- **Early adopters:** curated accounts use terms 3 days early; Bluesky lags X by 3 days.
- **Limitation:** few distinct texts (about 116 per day), so batch-size tuning and confidence
  calibration need real data.

---

## 12. Testing

82 tests, no network, under 2 seconds (`uv run pytest`).

- **Fakes instead of LLMs** (`tests/fakes.py`): `FakeLLM` returns canned structured output;
  `ScriptedAgentLLM` returns scripted tool calls, so the agent loop is tested step by step
  (budget stop, max rounds, parallel calls, no evidence → no conclusion).
- **Debate routing** with scripted verdicts: pass ends, reject ends, a challenge sends the
  objection back to the Investigator, 3 challenges = unresolved, an unreadable verdict never
  passes.
- **Mainstream checker:** only real search-result URLs count as sources; cache expiry.
- **End-to-end graph test** on mock data with fakes in the runtime context.
- **API tests** with FastAPI's `TestClient` on a temporary DB: no blocked terms, no handles,
  read-only connection.
- **Regression tests** for real bugs found in real runs (e.g. parallel tool calls on SQLite).
- Real-LLM checks are commands, not tests: `slangking scout-eval`, `slangking investigate`.

CI (`.github/workflows/ci.yml`): `uv sync --locked`, ruff check + format check, pytest.

---

## 13. Configuration (`.env`, see `.env.example`)

| Group | Settings |
|---|---|
| LLM | `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `SAFETY_LLM_PROVIDER`, `SAFETY_LLM_MODEL` |
| Skeptic + mainstream | `SKEPTIC_POSTS_PER_TERM`, `SKEPTIC_MAX_ROUNDS`, `MAX_DEBATE_ROUNDS`, `MAINSTREAM_CHECKER`, `MAINSTREAM_MAX_SEARCHES`, `MAINSTREAM_CACHE_DAYS`, `MAINSTREAM_DOMAINS_PATH` |
| Sources | `USE_MOCK_SOURCES`, `COMMUNITIES_PATH`, `X_DAILY_POST_CAP`, `X_COST_PER_POST`, `BLUESKY_DAILY_POST_CAP` |
| Scout + safety | `SCOUT_BATCH_SIZE`, `MAX_CANDIDATES_PER_DAY`, `BLOCKLIST_PATH` |
| Investigator | `INVESTIGATOR_POSTS_PER_TERM`, `INVESTIGATOR_MAX_ROUNDS`, `MAX_REVIEWS_PER_DAY`, `REVIEW_MIN_DAYS`, `REVIEW_MIN_ACCOUNTS` |
| Storage | `DB_PATH` |
| Tracing | `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` |

Communities (accounts, queries, per-community budgets) live in `config/communities.yaml`.

---

## 14. Commands

| Command | Does |
|---|---|
| `slangking daily [--date]` | the whole daily graph |
| `slangking collect [--date]` / `usage [--date]` | collection only / posts read and cost |
| `slangking candidates [--date]` | candidate list in the terminal |
| `slangking investigate "<term>"` | one Investigator run with a step-by-step trace |
| `slangking review "<term>"` | the Investigator ⇄ Skeptic debate with a step-by-step trace |
| `slangking mainstream "<term>" [--web] [--fresh]` | one mainstream lookup, with sources and tokens |
| `slangking investigations [--date]` | meanings, confidence and the Skeptic's verdict (with the mock answer key) |
| `slangking scout-eval [--date] [--batch-size]` | mock only: planted terms found by the Scout |
| `slangking serve [--port]` | web page + JSON API (docs at `/docs`) |
| `slangking ping` / `init-db` | check the LLM / create the database |

---

## What's not built yet

| Stage | Missing |
|---|---|
| 1 | real X and Bluesky clients (implement `Source`), daily scheduling (cron) |
| 5 (rest) | scoring (growth, spread, consistency, novelty), watchlist, Hunter, lifecycle (Candidate → Watchlist → Rising → Established / Discarded), lead time |
| 6 | evals: model comparison, with vs without Skeptic, cost per term, lead time; confidence calibration |
| 7 | Curator agent for the account list |
| 8 | MCP server, more communities |

Known open items: tune `SCOUT_BATCH_SIZE` on real posts; the Investigator reads no X yet;
no DB migrations; the web page shows unranked candidates.
