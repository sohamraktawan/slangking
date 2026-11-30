# SlangKing Architecture

How SlangKing is built today (end of Stage 4). For *what* it should do and *why*, see
[`DESIGN.md`](DESIGN.md). This document explains *how* the code does it.

**Status:** Stages 0–4 are built and run end to end on **mock data**. Real X and Bluesky
clients, ranking (Skeptic, scoring, lifecycle) and evals are not built yet; see
[What's not built yet](#whats-not-built-yet).

---

## 1. The big picture

```
                         config/communities.yaml
                                   │
 ┌──────────────────────── daily: `slangking daily` (one LangGraph graph) ─────────────────────────┐
 │                                                                                                  │
 │   collect ──────────► scout ──────────► safety ──────────► investigate ──────────► END           │
 │   plain code          1 LLM step        word list +        agent (its own          │
 │   reads ~1000 posts   finds candidate   1 LLM check        LangGraph loop) per     │
 │   within budgets      terms             per day            new term                │
 │      │                  │                  │                  │                    │
 └──────┼──────────────────┼──────────────────┼──────────────────┼────────────────────┘
        ▼                  ▼                  ▼                  ▼
     posts              terms            safety_checks       investigations
     api_usage          term_posts       (never public)      term_posts (examples)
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
| **Not everything is an agent** | Collector and safety word list are plain code; the Scout is a single LLM call; only the Investigator is an agent (it chooses tools and decides when to stop). |
| **Model-agnostic** | Only `llm.py` knows about providers. Everything else calls `get_chat_model()`. Switching Claude / OpenAI / local is one setting. |
| **Cost first** | Haiku by default, every LLM call logged with tokens, every post read logged with cost, hard caps at several levels ([section 8](#8-cost-controls)). |
| **Never trust the LLM where code can check** | Scout terms must appear in the posts they cite; example posts are chosen by number from posts actually read; safety fails closed. |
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
├── investigator_tools.py  Stage 3: the agent's tools + evidence/budget tracker
├── investigator.py        Stage 3: the agent (hand-built LangGraph loop)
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
START → collect → scout → safety → investigate → END
```

- **State (`DailyState`)**: a dict passed from node to node. Each node returns only the keys
  it changes (`collected`, `candidates`, `kept`, `blocked`, `investigated`); LangGraph merges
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

### investigate: runs the Investigator for each new term
Terms in `kept` without an investigation yet, up to `MAX_INVESTIGATIONS_PER_DAY`. Re-checking
known terms over time is the Hunter's job (Stage 5).

---

## 6. The Investigator agent (`investigator.py`, `investigator_tools.py`)

The only real agent so far: the LLM chooses which evidence to gather and when to stop;
code enforces the limits. Its own small LangGraph graph, built fresh per term:

```
START → agent ──should_continue?──yes──► tools (ToolNode) ──┐
          ▲            │ no                                  │
          └────────────┼─────────────────────────────────────┘
                       ▼
                    conclude → END
```

| Part | What it does |
|---|---|
| **State** | `term`, `messages` (with the `add_messages` reducer: nodes *append* messages), `rounds`, then `investigation` and `example_keys` from conclude |
| **agent** | The LLM with tools bound (`llm.bind_tools(tools)`). Replies with tool calls, or a note when done. Default effort (real decisions). |
| **should_continue** | Plain code: loop only if the LLM asked for tools **and** post budget **and** rounds remain. |
| **tools** | LangGraph's `ToolNode` runs the requested tools (in parallel threads) and appends results. |
| **conclude** | One structured call (`Investigation`: meaning, usage, example numbers, confidence 0–1, evidence note) over the numbered list of posts actually read. No posts read → no conclusion (the LLM is not allowed to guess). |

**Tools**, sharing one `Evidence` tracker (post budget left + every post seen):

| Tool | Source | Costs budget |
|---|---|---|
| `get_history(term)` | DB: first/last seen, days, accounts, earlier investigation | no |
| `search_stored_posts(term, kind, limit)` | DB, all collected days; `kind="usage"` or `"questions"`; skips posts already seen | yes |
| `search_bluesky(term, questions)` | Bluesky via `BudgetGuard` (posts saved to DB) | yes |
| `get_replies(post_id)` | Bluesky via `BudgetGuard`; X replies refused (no X budget for the Investigator yet) | yes |

Each tool result ends with "budget left: N posts", so the agent can pace itself.
Tools hold a shared **lock**: `ToolNode` runs parallel tool calls in threads, and one
SQLite connection must not be used by two threads at once (this crashed in the first real
run; there is a regression test).

`slangking investigate "<term>"` streams the graph (`stream_mode="updates"`) and prints every
step: which tool, which arguments, what came back.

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
| `investigations` | investigator | meaning, usage, confidence, evidence note, example post keys | yes |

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
| X spend | `X_DAILY_POST_CAP` hard cap in `BudgetGuard`; per-community `daily_post_budget`; `X_COST_PER_POST` for spend estimates; the Investigator reads **no X** for now |
| Re-runs | budgets computed from the usage log, so a second run on the same day reads 0 posts |
| Model | `claude-haiku-5-5` by default (`gpt-4.1-mini` for OpenAI) |
| Thinking tokens | Scout, safety and conclude run at `effort: low`; the agent at default |
| Output format | `json_schema` structured output (about half the tokens of `function_calling` in our test) |
| Scout input | identical texts sent once; short `[n]` numbers instead of ids |
| Agent | `INVESTIGATOR_POSTS_PER_TERM`, `INVESTIGATOR_MAX_ROUNDS`, `MAX_INVESTIGATIONS_PER_DAY`, only new terms |
| Visibility | every LLM call's tokens in `llm_calls`; every read in `api_usage`; `slangking usage` |

Measured on mock data (10 days, Haiku 5.5): about **$0.016 total** for scout + safety +
investigations.

---

## 9. Safety and privacy

- **Terms:** word list, then an LLM check; unsafe terms stay only in `safety_checks`.
- **Example posts:** must pass the word list before being linked or saved as examples.
- **API:** read-only connection (`mode=ro`); response models list exactly which fields go
  out; no author handles (counts only); blocked terms are unreachable (404).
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

66 tests, no network, under 2 seconds (`uv run pytest`).

- **Fakes instead of LLMs** (`tests/fakes.py`): `FakeLLM` returns canned structured output;
  `ScriptedAgentLLM` returns scripted tool calls, so the agent loop is tested step by step
  (budget stop, max rounds, parallel calls, no evidence → no conclusion).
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
| Sources | `USE_MOCK_SOURCES`, `COMMUNITIES_PATH`, `X_DAILY_POST_CAP`, `X_COST_PER_POST`, `BLUESKY_DAILY_POST_CAP` |
| Scout + safety | `SCOUT_BATCH_SIZE`, `MAX_CANDIDATES_PER_DAY`, `BLOCKLIST_PATH` |
| Investigator | `INVESTIGATOR_POSTS_PER_TERM`, `INVESTIGATOR_MAX_ROUNDS`, `MAX_INVESTIGATIONS_PER_DAY` |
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
| `slangking investigations [--date]` | meanings and confidence (with the mock answer key) |
| `slangking scout-eval [--date] [--batch-size]` | mock only: planted terms found by the Scout |
| `slangking serve [--port]` | web page + JSON API (docs at `/docs`) |
| `slangking ping` / `init-db` | check the LLM / create the database |

---

## What's not built yet

| Stage | Missing |
|---|---|
| 1 | real X and Bluesky clients (implement `Source`), daily scheduling (cron) |
| 5 | Skeptic agent (rejects decoys), scoring (growth, spread, consistency, novelty), watchlist, Hunter, lifecycle (Candidate → Watchlist → Rising → Established / Discarded) |
| 6 | evals: model comparison, with vs without Skeptic, cost per term, lead time; confidence calibration |
| 7 | Curator agent for the account list |
| 8 | MCP server, more communities |

Known open items: tune `SCOUT_BATCH_SIZE` on real posts; the Investigator reads no X yet;
no DB migrations; the web page shows unranked candidates.
