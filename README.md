# 👑 SlangKing

SlangKing reads X and Bluesky every day and flags rising slang terms, so you know them before
most people do. It tracks each term's lifecycle and drops terms that never take off.

The headline metric is **lead time**: how many days before a term goes mainstream SlangKing
flagged it. Full design: [`docs/DESIGN.md`](docs/DESIGN.md). How the code is built:
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

**Status:** Stage 5, part 1 (Skeptic agent + debate). Runs on generated mock posts until X keys are set up.
The pipeline is built stage by stage; see "Stages" in the design doc.

## Setup

```bash
uv sync
cp .env.example .env     # set LLM_PROVIDER and the matching API key
uv run slangking init-db # creates data/slangking.db
uv run slangking ping    # one test message to the configured LLM
```

## Collecting posts

Communities to read live in [`config/communities.yaml`](config/communities.yaml). Each has its
own daily post budget; adding a community is a config change only.

```bash
uv run slangking collect                     # read today's posts
uv run slangking collect --date 2026-11-15   # replay a past day (mock mode)
uv run slangking usage                       # posts read and estimated cost today
```

Every source call goes through `BudgetGuard` (`src/slangking/budget.py`), which enforces the
daily caps and logs each call to the `api_usage` table. Running `collect` twice on one day
reads nothing extra.

**Mock mode** (`USE_MOCK_SOURCES=true`, the default) generates deterministic fake posts in
`data/slangking.mock.db`: invented slang that rises day by day, one term that fizzles, and
decoys (a typo, a brand name, one person's catchphrase, a bot campaign, a mainstream word).
See `src/slangking/sources/mock.py`. Build a month of history:

```bash
for d in $(seq -w 1 30); do uv run slangking collect --date 2026-11-$d; done
```

**Run it daily** with cron (`crontab -e`):

```
0 9 * * * cd /path/to/slangking && /opt/homebrew/bin/uv run slangking collect >> data/collect.log 2>&1
```

## The daily pipeline

```bash
uv run slangking daily --date 2026-11-10       # collect -> scout -> safety (LangGraph)
uv run slangking candidates --date 2026-11-10  # the clean candidate list for that day
uv run slangking scout-eval --date 2026-11-10  # mock only: planted terms found by the Scout
uv run slangking investigations --date 2026-11-10       # meanings, confidence, examples
uv run slangking investigate "context goblin" --date 2026-11-10  # one term, step-by-step trace
uv run slangking review "tensored" --date 2026-11-10    # Investigator <-> Skeptic debate, traced
uv run slangking mainstream "rizz" --web                 # one paid web-search lookup
```

```
START -> collect -> scout -> safety -> review -> END      (src/slangking/graph.py)
```

- **collect** (plain code): see above.
- **scout** (one LLM step, not an agent): removes duplicate texts, sends posts to the LLM in
  numbered batches, gets structured output (Pydantic), and keeps a term only if it really
  appears in the posts it cites.
- **safety** (word list + one LLM call per day): drops sexual content, slurs and hate terms.
  Unsafe terms never reach the `terms` table, and example posts that match the word list
  are never linked. Every decision is stored in `safety_checks` (future training data for a
  fine-tuned safety model, set via `SAFETY_LLM_PROVIDER` / `SAFETY_LLM_MODEL`).

- **review** (two agents, `src/slangking/review.py`): for each new candidate, a debate.
  The **Investigator** works out the meaning; the **Skeptic** tries to prove it wrong (typo,
  brand or name, one person's catchphrase, bot or spam, not slang, no agreed meaning, already
  mainstream) with its own tools: author stats, usage per day, Bluesky, and a mainstream
  check. It passes, rejects (with a reason) or challenges; a challenge sends its objection
  back to the Investigator, up to 3 rounds, then "unresolved". Both agents run the same
  hand-built LangGraph loop (`src/slangking/agent_loop.py`) with different prompts and tools.

```
START -> investigate -> skeptic --pass/reject--> END
              ^             |
              +-- challenge (objection), up to 3 rounds
```

- **Mainstream check:** `MAINSTREAM_CHECKER=mock` (default) or `web`: one Claude call with
  Anthropic's web search, limited to credible dictionary and news domains
  (`config/mainstream_domains.txt`). Only sources that really came back from the search count.
  Lookups are cached for 7 days. Cost: $10 per 1,000 searches plus about 15K input tokens.

Every LLM call's tokens are logged to `llm_calls`. Haiku runs at `effort: low` and with
`json_schema` structured output, the cheaper of the two methods in our test.

The word list in `config/blocklist.txt` is the English list from
[LDNOOBW](https://github.com/LDNOOBW/List-of-Dirty-Naughty-Obscene-and-Otherwise-Bad-Words)
(CC-BY-4.0).

## Web page

```bash
uv run slangking serve            # http://localhost:8000, API docs at /docs
```

A FastAPI app (`src/slangking/api.py`) with a read-only JSON API and one static page
(`src/slangking/web/index.html`, plain HTML + JS):

| Endpoint | Returns |
|---|---|
| `GET /api/terms` | every candidate: meaning, confidence, days seen, accounts, one example |
| `GET /api/terms/{term}` | detail: usage, evidence note, examples, posts per day |
| `GET /api/health` | `{"ok": true, "terms": N, "mock": true}` |

The API opens SQLite read-only, exposes only terms that passed the safety filter, and
never returns author handles (counts only). The page inserts all text with `textContent`,
so post text can never run as code. Candidates are not ranked yet (Stage 5).

## Switching models

All LLM access goes through `get_chat_model()` in `src/slangking/llm.py`. Agent code never
names a provider, so switching is one setting in `.env`:

| `LLM_PROVIDER` | Needs | Default model |
|---|---|---|
| `anthropic` | `ANTHROPIC_API_KEY` | `claude-haiku-5-5` |
| `openai` | `OPENAI_API_KEY` | `gpt-4.1-mini` |
| `local` | an OpenAI-compatible server at `LLM_BASE_URL` (Ollama by default) | `llama3.2` |

Set `LLM_MODEL` to override the model. You can also try one without editing `.env`:

```bash
uv run slangking ping --model claude-sonnet-5-5   # e.g. try a stronger model once
```

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format .
```

```
src/slangking/
├── config.py       # settings from .env (pydantic-settings)
├── llm.py          # the only file that knows about LLM providers
├── db.py           # SQLite connection, schema and queries
├── communities.py  # loads config/communities.yaml
├── sources/        # Post model + Source interface; mock.py = fake posts
├── budget.py       # BudgetGuard: daily caps + usage log for every source call
├── collector.py    # daily collection (plain code, no LLM)
├── schemas.py      # Pydantic shapes the LLM must answer in
├── prompts.py      # system prompts
├── scout.py        # Scout: finds candidate terms (one LLM step)
├── safety.py       # word list + LLM safety check
├── agent_loop.py          # the hand-built LangGraph agent loop both agents use
├── investigator.py        # Investigator agent
├── investigator_tools.py  # its tools + per-term evidence/budget tracker
├── skeptic.py             # Skeptic agent
├── skeptic_tools.py       # its tools: author stats, usage per day, Bluesky, mainstream
├── review.py              # the Investigator <-> Skeptic debate (a graph of two agents)
├── mainstream.py          # mainstream checkers: mock + web search
├── graph.py        # the daily LangGraph graph
├── api.py          # FastAPI: read-only JSON API + serves the page
├── web/index.html  # the web page (plain HTML + JS)
└── cli.py          # init-db, ping, collect, usage, daily, candidates,
                    #   scout-eval, investigate, investigations, review,
                    #   mainstream, serve
```
