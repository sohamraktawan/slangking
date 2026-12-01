# SlangKing Architecture

How SlangKing is built today (Stage 5, part 1: the Verifier). For *what* it should do and *why*, see
[`DESIGN.md`](DESIGN.md). This document explains *how* the code does it.

**Status:** Stages 0–4 and the Verifier (Stage 5, part 1) are built and run end to end on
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
 │   plain code          1 LLM step        word list +        pipeline per eligible   │
 │   reads ~1000 posts   finds candidate   1 LLM check        Investigator → Verifier │
 │   within budgets      terms             per day            (two agents, ≤3 rounds) │
 │      │                  │                  │                  │                    │
 └──────┼──────────────────┼──────────────────┼──────────────────┼────────────────────┘
        ▼                  ▼                  ▼                  ▼
     posts              terms            safety_checks       investigations, terms.status
     api_usage          term_posts       (never public)      verifications, lookup_cache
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
| **Not everything is an agent** | Collector and safety word list are plain code; the Scout is a single LLM call; only the Investigator and the Verifier are agents (they choose tools and decide when to stop). |
| **Model-agnostic** | Only `llm.py` knows about providers. Everything else calls `get_chat_model()`. Switching Claude / OpenAI / local is one setting. |
| **Cost first** | Haiku by default, every LLM call logged with tokens, every post read logged with cost, hard caps at several levels ([section 8](#8-cost-controls)). |
| **Never trust the LLM where code can check** | Scout terms must appear in the posts they cite; example posts are chosen by number from posts actually read; mainstream sources must be real search results; safety fails closed; every Verifier check is computed by code and needs evidence; a fatal check always rejects. |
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
├── verifier_checks.py     Stage 5: the Verifier's mandatory checks (plain code)
├── verifier_tools.py      Stage 5: the Verifier's tool registry, budget, grounding, logging
├── verifier.py            Stage 5: the Verifier (agent / fixed / none modes, code rules)
├── pipeline.py            Stage 5: investigate → verify → route (a graph of two agents)
├── lookups.py             Stage 5: web, Wikipedia/Wikidata, arXiv (mock + live), cached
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

### review: runs the pipeline for each term with enough evidence
Terms in `kept` that are still `candidate` **and pass the evidence gate** (plain code):
seen on at least `REVIEW_MIN_DAYS` (3) days and used by at least `REVIEW_MIN_ACCOUNTS` (5)
accounts **outside our curated list** (curated accounts are early adopters by design; a
term only they use is too early to judge, not "concentrated"),
up to `MAX_REVIEWS_PER_DAY`. (History: the earlier Skeptic judged every term on day 1,
when real rising slang has only 2–3 accounts, and rejected all planted terms as "one
person's catchphrase"; a rejection is final.) Terms below the gate show as "waiting for
evidence". See
[section 6](#6-the-agents-investigator--verifier). Re-checking known terms over time will be
the Hunter's job (later in Stage 5).

---

## 6. The agents: Investigator → Verifier

Two agents, one loop. Both run the same small hand-built LangGraph graph
(`agent_loop.py`); they differ only in prompt, tools, budget and conclude step:

```
START → agent ──should_continue?──yes──► tools (ToolNode) ──budget left?──yes──► agent
          │ no                                               │ no
          ▼                                                  ▼
       conclude → END  ◄─────────────────────────────────────┘
```

| Part | What it does |
|---|---|
| **State** | `term`, `messages` (with the `add_messages` reducer: nodes *append* messages), `rounds`, `result` |
| **agent** | The LLM with tools bound (`llm.bind_tools(tools)`). Replies with tool calls, or a note when done. |
| **should_continue** | Plain code: loop only if the LLM asked for tools **and** `has_budget()` **and** rounds remain. The LLM chooses *what* to look at; code enforces the *limits*. |
| **tools** | LangGraph's `ToolNode` runs the requested tools, in parallel threads when the LLM asks for several at once. If the budget is gone afterwards, the loop skips the extra LLM turn and goes straight to conclude. |
| **conclude** | Agent-specific (below). |

Threads and SQLite: one Python `sqlite3` connection must not be used by two threads at
once. Each agent's tools share **one lock** that guards the database (and shared state)
only; network calls (web search, Wikipedia, arXiv) run outside it, so independent tools
really run in parallel.

### Investigator (`investigator.py`, `investigator_tools.py`): what does the term mean?

| Tool | Source | Costs budget |
|---|---|---|
| `get_history(term)` | DB: first/last seen, days, accounts, earlier investigation | no |
| `search_stored_posts(term, kind, limit)` | DB, all collected days; `kind="usage"` or `"questions"`; skips posts already seen | yes |
| `search_bluesky(term, questions)` | Bluesky via `BudgetGuard` (posts saved to DB) | yes |
| `get_replies(post_id)` | Bluesky via `BudgetGuard`; X replies refused (no X budget yet) | yes |

Conclude → `Investigation` (meaning, usage, example numbers, confidence, evidence note)
over the numbered list of posts actually read; no posts read → no conclusion. It returns
its whole **conversation** and the IDs of every post it read (`investigations.evidence_posts`).
For a re-check it **continues that conversation** with the Verifier's request appended
(open tool calls are closed first, as the API requires), with the posts it already read
still counted.

### Verifier (`verifier.py`, `verifier_checks.py`, `verifier_tools.py`)

**Clean context.** Its only input is a `Report`: term, claimed meaning, confidence, the
evidence post IDs, and the example texts (for the moderation check). It never sees the
Investigator's messages or reasoning.

**1. Mandatory checks, plain code, always first, no budget used.** A fatal one means an
immediate reject with no tool calls:
- `moderation_check`: the word list on the term, the claimed meaning and the example
  posts. Because an unsafe term must never stay public, the pipeline then **removes** it
  from `terms`, `term_posts` and `investigations` and records it in `safety_checks`.
- `account_concentration`: the share of **searched** usage posts (not questions) from the
  top 3 accounts; fatal above `CONCENTRATION_MAX_TOP3` (0.60). Posts from our curated
  accounts' timelines (labelled `@handle` by the Collector) are left out: we read ~66 posts
  a day from each, so they were always the top 3. That bias first made every term look
  concentrated (67–85%); measured fairly, the viral term is at 36% and the catchphrase at 96%.

**2. Tools, by `VERIFIER_MODE`:** `agent` (the LLM picks tools in the shared loop), `fixed`
(every tool in a fixed order, early exit at the first fatal check), `none` (accept; the
baseline for evals).

**The tool registry.** Each tool is one `VerifierTool` entry: name, description, an
arguments model (always a `why`, which is logged) and a `run` function that returns a
`Check`. `as_langchain_tools` turns the registry into LangChain tools and wraps every call
in `run_tool`, which applies the budget, grounding and logging in one place. Adding a tool
= one registry entry; no agent code changes.

| Tool | Measured value | Fatal / weakening (defaults) | Source |
|---|---|---|---|
| `web_search` | explainer pages for **this** meaning; earliest date | ≥ 3: fatal; 1–2: weakening | `lookups.web`: one Claude call with Anthropic web search (`web_search_20250305`) on `config/web_domains.txt`; the LLM marks each page same/other meaning; code keeps only real result URLs |
| `entity_lookup` | best matching product/company/person/model | exact name (Wikipedia qualifiers like "(AI)" ignored): fatal; close: weakening | Wikipedia + Wikidata |
| `arxiv_search` | papers with the term in title/abstract | ≥ 20: fatal; ≥ 3: weakening | arXiv API (3 s between calls) |
| `fresh_sample` | new usage posts the Investigator never saw (`exclude` = evidence IDs) | < 5: weakening | stored posts, then Bluesky |
| `meaning_fit_judge` | share of fresh posts the claimed meaning explains | < 0.5: weakening | small clean-context LLM call labels each post (fits? which sense?); **code computes the share** |
| ↳ `meaning_consistency` | share of fresh posts using the most common sense | < 0.7: weakening | same call, second check: the judge first lists the distinct senses (1–3; aspects or consequences of one meaning count as one), then numbers each post's sense; code computes the share |

Why `meaning_consistency` exists, and why the judge lists senses first (two mock-run
lessons): (1) a claim that honestly lists two meanings "fits" every post (ghost prompt:
meaning fit 1.0) and was accepted, though people clearly disagree; (2) when the judge
labelled each post's sense in free text, it split ONE meaning into its aspects
("same answer, more tokens" / "higher API bill" for yapflation) and disputed a clear term.
Listing the senses once, from all posts, before assigning them fixed that.

**Grounding.** A `Check` has name, measured value, threshold, evidence (URLs, post IDs,
paper IDs) and effect (`fatal` / `weakening` / `ok`), always computed by code. A check with
no evidence is discarded (still logged).

**3. Decide.** One structured call over the checks returns a `VerifierDecision` (verdict,
reason, checks relied on, optional `reinvestigate_request`). Code has the last word
(`apply_rules`): any fatal check → reject; a reject with no fatal or weakening check →
disputed; an unreadable decision → disputed.

**Budget** (`VerifierBudget`, per term): `VERIFIER_MAX_TOOL_CALLS` (6, reserved atomically
so parallel calls can't overshoot), `VERIFIER_FRESH_POSTS` (20), `VERIFIER_MAX_COST_USD`
(0.03, from tokens and searches at the configured prices). When it runs out, tools answer
"budget exhausted" and the Verifier decides with what it has.

**Logging.** `verifications`: one row per run (mode, verdict, reason, checks, tool calls,
API calls, tokens, cost, latency). `verifier_tool_calls`: one row per call (tool, why,
measured value, effect, API calls, tokens, latency).

### The pipeline (`pipeline.py`): a graph whose nodes are whole agents

```
START → investigate → verify → route ─┬─ accept   → terms.status = accepted  (next: scoring)
            ▲                         ├─ reject   → discarded (reason saved) / removed if unsafe
            │                         └─ disputed → watchlist (low confidence)
            └── reinvestigate_request, re-checks left (REINVESTIGATE_MAX = 1)
```

A request with no re-checks left, or a re-check that finds nothing, becomes disputed.
`slangking verify "<term>"` runs the pipeline for one term with a live trace of both
agents and prints every check, the tools chosen and why, and the cost.

### Lookups (`lookups.py`)

`VERIFIER_LOOKUPS=mock|live`: the mock versions read `MOCK_WEB_PAGES`, `MOCK_ENTITIES` and
`MOCK_ARXIV_COUNTS` (mock pages are still judged by a real LLM call); the live ones call
Anthropic web search, Wikipedia/Wikidata (generic User-Agent, no personal data) and arXiv.
Results are cached in `lookup_cache` for `LOOKUP_CACHE_DAYS` (7). Web search lessons from
Stage 5 part 1 still apply: the basic tool version cited real results while the
dynamic-filtering version once cited a URL "from memory"; some news sites block Anthropic's
crawler and make the API reject the whole domain list.

---

## 7. Data model (SQLite, `db.py`)

| Table | Written by | Holds | Public? |
|---|---|---|---|
| `posts` | collector, investigator tools | raw posts (incl. author handles) | **no** |
| `api_usage` | BudgetGuard | one row per source call: posts read, est. cost | no |
| `llm_calls` | every LLM call | purpose, model, latency, input/output tokens | no |
| `safety_checks` | safety | every verdict (safe or not), by word list or model | **no** |
| `terms` | safety node, pipeline | terms that passed safety: first/last seen, scout reason, status (`candidate` / `accepted` / `watchlist` / `discarded`) and reason | yes |
| `term_posts` | safety, investigator | links term → example posts (word-list clean only) | yes (text only) |
| `investigations` | investigator | meaning, usage, confidence, evidence note, example post keys, evidence post keys (one row per run, incl. re-checks) | yes (not evidence ids) |
| `verifications` | verifier | one row per run: mode, verdict, reason, checks (JSON), tool/API calls, tokens, cost, latency | checks yes |
| `verifier_tool_calls` | verifier | one row per tool call: tool, why, measured value, effect, API calls, tokens, latency | no |
| `lookup_cache` | lookups | cached web / entity / arXiv results | no |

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
| Web search | the most expensive item ($10 per 1,000 searches + ~15K tokens): `WEB_MAX_SEARCHES=1`, 7-day cache, mock by default (`VERIFIER_LOOKUPS`) |
| Verifier | mandatory checks are free and run first (a fatal one stops everything); `VERIFIER_MAX_TOOL_CALLS`, `VERIFIER_FRESH_POSTS`, `VERIFIER_MAX_COST_USD` per term |
| Re-runs | budgets computed from the usage log, so a second run on the same day reads 0 posts |
| Model | `claude-haiku-5-5` by default (`gpt-4.1-mini` for OpenAI) |
| Thinking tokens | Scout, safety and conclude run at `effort: low`; the agent at default |
| Output format | `json_schema` structured output (about half the tokens of `function_calling` in our test) |
| Scout input | identical texts sent once; short `[n]` numbers instead of ids |
| Evidence gate | no investigation or verification (no LLM cost) until `REVIEW_MIN_DAYS` / `REVIEW_MIN_ACCOUNTS` are met |
| Agents | `INVESTIGATOR_POSTS_PER_TERM`, `INVESTIGATOR_MAX_ROUNDS`, `REINVESTIGATE_MAX`, `MAX_REVIEWS_PER_DAY`, only candidates that pass the evidence gate |
| Visibility | every LLM call's tokens in `llm_calls`; every read in `api_usage`; `slangking usage` |

Measured on mock data (Haiku 5.5): scout + safety + investigations for 10 days cost about
**$0.016**; the Verifier costs about **$0.0006 per term in `fixed` mode and $0.002 in `agent`
mode** (mock lookups; a live web search adds about $0.012); the whole 20-day mock run cost
about **$0.07**.

**First mode comparison** (`slangking verifier-eval`, 9 mock claims): `fixed` and `agent`
both got 9/9 verdicts right; `none` accepted all 4 decoys (jargon, mainstream, catchphrase,
two meanings). On this data the agent's own tool choice added cost (3×) and time (2.5×)
without changing a verdict, because every case needs every tool. Whether the agent earns its
cost on real data is a Stage 6 question.

---

## 9. Safety and privacy

- **Terms:** word list, then an LLM check; unsafe terms stay only in `safety_checks`.
- **Example posts:** must pass the word list before being linked or saved as examples.
- **API:** read-only connection (`mode=ro`); response models list exactly which fields go
  out; no author handles (counts only); blocked terms are unreachable (404).
- **Agents:** the Verifier's concentration check returns numbers and post IDs only; author
  handles never reach an LLM prompt or the API. The moderation check reports where a word
  matched, never the word.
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
- **Decoys:** a typo, a fictional brand, one person's catchphrase (with a few friends
  quoting it), a bot campaign of days-old accounts, an already-mainstream word.
- **Verifier test cases:** `yapflation` (viral from day 1, expected accept), `orca-9` (a
  model codename: entity lookup), `sparse grafting` (jargon: arXiv), `ghost prompt` (two
  competing meanings: disputed), pages about "drip" as fashion (a different meaning that
  must not count for "agent drip"). Unsafe content is only covered by tests (dummy word
  list), never by mock data.
- **Early adopters:** curated accounts use terms 3 days early; Bluesky lags X by 3 days.
- **Limitation:** few distinct texts (about 116 per day), so batch-size tuning and confidence
  calibration need real data.

---

## 12. Testing

82 tests, no network, under 2 seconds (`uv run pytest`).

- **Fakes instead of LLMs** (`tests/fakes.py`): `FakeLLM` returns canned structured output;
  `ScriptedAgentLLM` returns scripted tool calls, so the agent loop is tested step by step
  (budget stop, max rounds, parallel calls, no evidence → no conclusion).
- **Verifier:** each check's measured value, threshold and effect; checks without evidence
  discarded; mandatory checks stop everything; code rules (fatal → reject, ungrounded
  reject → disputed); budget limits (also with parallel calls); agent / fixed / none modes;
  logging with `why`; a new tool added through the registry only.
- **Pipeline:** accept / reject / disputed / unsafe-removed routing; one re-check that
  continues the Investigator's conversation; a second request becomes disputed.
- **Lookups:** only real search-result URLs count; cache expiry; mock data by date.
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
| Verifier | `VERIFIER_MODE`, `VERIFIER_LOOKUPS`, `VERIFIER_MAX_TOOL_CALLS`, `VERIFIER_FRESH_POSTS`, `VERIFIER_MAX_COST_USD`, `VERIFIER_MAX_ROUNDS`, `REINVESTIGATE_MAX`, `CONCENTRATION_MAX_TOP3`, `WEB_PAGES_FATAL`, `ARXIV_WEAK`, `ARXIV_FATAL`, `FRESH_MIN_POSTS`, `MEANING_FIT_MIN`, `LOOKUP_CACHE_DAYS`, `WEB_MAX_SEARCHES`, `WEB_DOMAINS_PATH`, prices (`LLM_INPUT_USD_PER_MTOK`, `LLM_OUTPUT_USD_PER_MTOK`, `WEB_SEARCH_USD`) |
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
| `slangking verify "<term>" [--mode]` | investigate + verify one term with a live trace, every check, tools chosen and why, cost |
| `slangking lookup web\|entity\|arxiv "<term>" [--live]` | one lookup, to check the services |
| `slangking investigations [--date]` | meanings, confidence and status (with the mock answer key) |
| `slangking scout-eval [--date] [--batch-size]` | mock only: planted terms found by the Scout |
| `slangking serve [--port]` | web page + JSON API (docs at `/docs`) |
| `slangking ping` / `init-db` | check the LLM / create the database |

---

## What's not built yet

| Stage | Missing |
|---|---|
| 1 | real X and Bluesky clients (implement `Source`), daily scheduling (cron) |
| 5 (rest) | scoring (growth, spread, consistency, novelty), watchlist, Hunter, lifecycle (Candidate → Watchlist → Rising → Established / Discarded), lead time |
| 6 | evals: model comparison, Verifier modes (agent / fixed / none), cost per term, lead time; confidence calibration |
| 7 | Curator agent for the account list |
| 8 | MCP server, more communities |

Known open items: tune `SCOUT_BATCH_SIZE` on real posts; the Investigator reads no X yet;
no DB migrations; the web page shows unranked candidates.
