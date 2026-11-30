# 👑 SlangKing

**SlangKing reads X every day and flags rising slang terms so you know them before most
people do. On average it catches a term _N_ days before it goes mainstream.**

_N_ is measured, not claimed. Every term SlangKing flags is tracked until it crosses the
mainstream threshold, and `slangking stats` reports the real average lead time and hit rate.

Built with **LangGraph** (agent orchestration) and **LangChain** (X tool, prompts, structured
output, model abstraction). The agent can use **Claude** or **OpenAI**, switchable with one env var.

## How it works

```
START ─┬─> scout ⇄ tools ─> collect ─> extract ─> decode ─┬─> measure ─> detect ─> END
       │   discovery agent (LLM + X search tool)           │   tracking (X volumes + rules)
       └──────────────── --no-discover ────────────────────┘
```

**Discover (agentic, LLM):**

| Node | What it does |
|---|---|
| `scout` | LLM agent writes X search queries hunting emerging slang and calls the tool |
| `tools` | LangGraph `ToolNode` running the LangChain `search_x_posts` tool (X API v2 recent search) |
| `collect` | Merges and de-duplicates posts from every search |
| `extract` | Structured-output LLM pulls slang terms; already-known terms are skipped |
| `decode` | Structured-output LLM defines each new term and adds it to the watchlist |

**Track (deterministic, no LLM):**

| Node | What it does |
|---|---|
| `measure` | X API v2 **counts** endpoint gives daily post volume per watched term (6 complete days) |
| `detect` | Classifies each term and records state transitions in SQLite |

**Term lifecycle:** `tracking → rising → mainstream`

- **Rising** 🚩: recent 3-day avg volume ≥ 2× the days before, ≥ 20 posts/day, still below the
  mainstream line. The first flag date is recorded once and never moves.
- **Mainstream** 📣: recent avg ≥ 2,000 posts/day. This is final: the term leaves the watchlist.
- **Lead time** = `mainstream_at − first_flagged`. Terms that are already mainstream when first
  discovered never count as catches, so the metric can't be inflated.

All thresholds are configurable in `.env`. "Mainstream" is currently measured as X volume.
Other signals (Google Trends, news mentions) could be added in `detector.py`.

## Setup

```bash
uv sync
cp .env.example .env     # add ANTHROPIC_API_KEY or OPENAI_API_KEY, and X_BEARER_TOKEN
```

## Usage

```bash
uv run slangking daily                     # the daily job: discover + measure + flag
uv run slangking daily --focus gaming      # steer discovery
uv run slangking daily --no-discover       # re-measure only (no LLM cost)
uv run slangking rising                    # what's rising right now
uv run slangking stats                     # average lead time before mainstream
uv run slangking term "aura farming"       # one term's record
uv run slangking search '"no cap" lang:en' # test X credentials
```

Run it daily with cron (`crontab -e`):

```
0 9 * * * cd /path/to/slangking && /opt/homebrew/bin/uv run slangking daily >> data/daily.log 2>&1
```

### Try it offline (mock mode)

Mock mode uses sample posts and simulated volumes in a separate DB (`data/slangking.mock.db`),
and lets you replay dates:

```bash
uv run slangking daily --mock --date 2026-11-24          # discovery (needs an LLM key)
for d in 25 26 27 28 29 30; do uv run slangking daily --mock --no-discover --date 2026-11-$d; done
uv run slangking stats --mock
```

### LangGraph Studio

```bash
uvx --from "langgraph-cli[inmem]" langgraph dev
```

## X API notes

- Discovery uses `GET /2/tweets/search/recent`. Tracking uses `GET /2/tweets/counts/recent`.
  Check that your X developer access level includes **both** endpoints.
- Both only reach back 7 days, so SlangKing builds its own history by running daily.
- Each daily run makes up to `MAX_TRACKED_TERMS` counts calls. Rate limits (429) stop
  measurement early without failing the run.

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format .
```

```
src/slangking/
├── config.py        # pydantic-settings, reads .env
├── llm.py           # Claude/OpenAI via LangChain init_chat_model
├── schemas.py       # Post, DecodedSlang, TermStatus, TermSignal, LeadTimeStats
├── prompts.py       # LangChain prompt templates
├── detector.py      # pure trend logic + lead-time stats
├── store.py         # SQLite: terms, daily_counts, runs
├── tools/x_api.py   # X API client, LangChain search tool, volume counter
├── tools/mock.py    # offline posts + simulated volumes
├── graph/           # LangGraph state, nodes, builder
├── studio.py        # graph export for langgraph.json
└── cli.py           # Typer CLI
```
