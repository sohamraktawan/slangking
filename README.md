# 👑 SlangKing

SlangKing reads X and Bluesky every day and flags rising slang terms, so you know them before
most people do. It tracks each term's lifecycle and drops terms that never take off.

The headline metric is **lead time**: how many days before a term goes mainstream SlangKing
flagged it. Full design: [`docs/DESIGN.md`](docs/DESIGN.md).

**Status:** Stage 1 (Collector). Runs on generated mock posts until X keys are set up.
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
└── cli.py          # init-db, ping, collect, usage
```
