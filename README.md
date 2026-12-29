# 👑 SlangKing

[![CI](https://github.com/sohamraktawan/slangking/actions/workflows/ci.yml/badge.svg)](https://github.com/sohamraktawan/slangking/actions/workflows/ci.yml)

SlangKing reads X and Bluesky every day and flags rising slang terms, so you know them before
most people do. It tracks each term's lifecycle and drops terms that never take off.

The headline metric is **lead time**: how many days before a term goes mainstream SlangKing
flagged it. Full design: [`docs/DESIGN.md`](docs/DESIGN.md). How the code is built:
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

**Status:** Stage 5: Investigator (is it rising?) + Decoder (what does it mean?) + a
website of published words. Runs on generated mock data until X keys are set up.
The pipeline is built stage by stage; see "Stages" in the design doc.

## Tech stack

Python 3.12 · [LangGraph](https://github.com/langchain-ai/langgraph) agents ·
LangChain model interfaces (Anthropic, OpenAI or a local model, one setting) · Pydantic for
every LLM answer · SQLite · FastAPI + a plain HTML page · LangSmith tracing · pytest + ruff.

## Setup

Needs Python 3.11+ and [uv](https://docs.astral.sh/uv/). API keys live only in `.env`
(gitignored); `.env.example` lists every setting.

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

**Mock mode** (`X_SOURCE=mock`, `BLUESKY_SOURCE=mock`, the default) generates deterministic fake data in
`data/slangking.mock.db` with plain code (no LLM): posts, daily counts, replies, account
bios and web pages. Invented slang rises day by day, one term fizzles, one has two
meanings, and there are traps (a typo, a product, a model codename, paper jargon, one
person's catchphrase, a bot campaign, a mainstream word, established acronyms).
See `src/slangking/sources/mock.py`. Build a month of history:

```bash
for d in $(seq -w 1 30); do uv run slangking collect --date 2026-11-$d; done
```

**Real data (Bluesky only):** set `X_SOURCE=off`, `BLUESKY_SOURCE=live` and `LOOKUPS=live` in `.env`.
Posts go to `data/slangking.db`. No login is needed; if Bluesky answers 403, add an app
password (`BLUESKY_HANDLE`, `BLUESKY_APP_PASSWORD`).

**Run it daily** with cron (`crontab -e`):

```
0 9 * * * cd /path/to/slangking && /opt/homebrew/bin/uv run slangking collect >> data/collect.log 2>&1
```

## The daily pipeline

```bash
uv run slangking daily --date 2026-11-10       # the whole graph for one day
uv run slangking candidates --date 2026-11-10  # candidates, status, the Scout's reason
uv run slangking investigations --date 2026-11-10   # the Investigator's verdicts
uv run slangking published --date 2026-11-10   # the published word list
uv run slangking investigate "context goblin" --date 2026-11-10  # one term, traced
uv run slangking decode "ghost prompt" --date 2026-11-10         # one term, traced
uv run slangking scout-eval --date 2026-11-10  # mock only: planted terms found by the Scout
uv run slangking lookup web rizz --live        # one real lookup (web search is paid)
```

```
START -> collect -> scout -> safety -> investigate -> decode -> publish -> END   (graph.py)
```

- **collect** (plain code): see above.
- **scout** (one LLM step, not an agent): code first computes signals for every phrase in
  today's posts (posts, accounts, novelty vs our older posts). The Scout then picks terms,
  answers its checklist for each and decides candidate or not. Its reason starts with
  counts made by code: "seen in 14 posts by 11 accounts today, 3 asking what it means".
- **safety** (word list + one LLM call per day): drops sexual content, slurs and hate
  terms. Every decision is stored in `safety_checks` (future training data for a fine-tuned
  safety model, set via `SAFETY_LLM_PROVIDER` / `SAFETY_LLM_MODEL`).
- **investigate** (agent): *is it rising slang?* Its checklist guides which tools it calls.
  Tools measure the word's history on X and Bluesky (posts per day, accounts per day and
  new ones joining, one-person and spam patterns, people asking what it means), search
  interest, replies, the web and Wikipedia/arXiv. No hard-coded thresholds: the agent
  decides **rising**, **too_early** (and when to look again) or **not_rising** (and what it
  is instead).
- **decode** (agent): *what does it mean?* Reads posts, replies, the bios of people who use
  it and the web; gives meaning, usage, who uses it, other meanings and a confidence.
- **publish** (plain code): word-list check on everything public, then a snapshot of all
  the context in the day's published list.

**Checklists.** The Scout and the Investigator answer a versioned YAML checklist before they
decide ([`config/checklists/`](config/checklists)): per item yes / no / unclear / skipped
plus evidence, then `other`, a verdict, a confidence and a reason. Signals are numbers made
by code; knobs in [`config/knobs.yaml`](config/knobs.yaml) are guide values the agent
compares them with. Knobs are guidance, not rules: the agent decides and explains when it
goes against one. The prompt text and the answer schema are generated from the YAML, so
adding an item is a file edit. Every answer is logged in `checklist_runs` with the
checklist version and knob values. First experiment:
[`docs/experiments/2026-12-checklists-v1`](docs/experiments/2026-12-checklists-v1/README.md);
v2 (a fixed growth item, full traces and case studies):
[`docs/experiments/2026-12-checklists-v2`](docs/experiments/2026-12-checklists-v2/README.md).

Both agents run one hand-built LangGraph loop (`agent_loop.py`) and give their final answer
as a tool call, so no extra LLM call is needed. Every LLM call's tokens are logged to
`llm_calls`, every tool call to `agent_tool_calls`, and every step of every agent run
(prompts, thinking summary, tool calls with full results, answer) to `agent_trace`;
`slangking trace --term <term>` prints one term's full story.

The word list in `config/blocklist.txt` is the English list from
[LDNOOBW](https://github.com/LDNOOBW/List-of-Dirty-Naughty-Obscene-and-Otherwise-Bad-Words)
(CC-BY-4.0).

## Lifecycle Manager (daemon)

Every word marked rising joins a **watchlist**. The Lifecycle Manager re-checks the due words
once a day and decides: still rising, peaking, **took off** (went mainstream: a success, with
lead time), **dead** or a **false alarm**. The last three leave the list. Everything that happens
is saved as feedback for the Improver (the next stage); a word that leaves gets its whole
lifecycle in one report.

```bash
uv run slangking lifecycle daemon        # runs forever: one pass a day from LIFECYCLE_HOUR
uv run slangking lifecycle run           # one pass now, printing every step
uv run slangking watchlist               # what it is watching, and what left
uv run slangking feedback --full         # what the Improver will read
```

To keep the daemon running on macOS, save this as
`~/Library/LaunchAgents/com.slangking.lifecycle.plist` (fix the two paths), then run
`launchctl load ~/Library/LaunchAgents/com.slangking.lifecycle.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.slangking.lifecycle</string>
  <key>WorkingDirectory</key><string>/path/to/slangking</string>
  <key>ProgramArguments</key>
  <array><string>/path/to/uv</string><string>run</string><string>slangking</string>
         <string>lifecycle</string><string>daemon</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>/tmp/slangking-lifecycle.log</string>
  <key>StandardErrorPath</key><string>/tmp/slangking-lifecycle.log</string>
</dict></plist>
```

## Web page

```bash
uv run slangking serve            # http://localhost:8000, API docs at /docs
```

| Endpoint | Returns |
|---|---|
| `GET /api/terms` | published terms: meaning, confidence, other meanings, one example |
| `GET /api/terms/{term}` | everything collected: usage, who uses it, examples, the Investigator's verdict, posts / questions per day, account spread, web pages |
| `GET /api/judged` | terms judged not rising or too early, with the reason (behind a toggle) |
| `GET /api/health` | `{"ok": true, "published": N, "mock": true}` |

The API opens SQLite read-only and serves only published snapshots (which passed the word
list) and the judged list. No author handles anywhere. The page inserts all text with
`textContent`, so post text can never run as code.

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

## Privacy (GDPR)

Real posts are personal data, so the repo and the pipeline keep them to a minimum.

- **Nothing personal in git.** The database (`data/`, `*.db`), `.env` and real account lists
  are gitignored. `config/communities.yaml` holds placeholders only; put real handles in
  `config/communities.local.yaml` and set `COMMUNITIES_PATH` to it. The repo, its tests and
  its experiments use mock data.
- **No API keys in git.** Keys live only in `.env` (`.env.*` is ignored too, except
  `.env.example`). Use a Bluesky app password, never the account password.
- **Delete raw posts when testing is done:** `uv run slangking purge-raw` shows what would be
  deleted; add `--yes` to delete posts, handles and agent transcripts (see
  `src/slangking/privacy.py`). Terms, verdicts, published snapshots and numbers stay.
- **Where data goes:** post texts are sent to the LLM provider you configure (`LLM_PROVIDER`).
  Anthropic and OpenAI don't train on API inputs by default (check your organization's
  data settings), or run a local model (`LLM_PROVIDER=local`) and nothing leaves your
  machine. Web search sends only the term. LangSmith tracing would send full transcripts
  to LangChain's servers, so the settings refuse it with real data.
- **No real post is published:** examples on the site are sentences the Decoder writes,
  each based on a post it read and checked by code not to copy it (at most 5 words in a
  row), so no author can be found by searching them. Agent text is scrubbed of @mentions
  and handles.

## Roadmap

| Stage | What | Status |
|---|---|---|
| 0 | Repo, model-agnostic LLM layer, SQLite | ✅ |
| 1 | Collector driven by `config/communities.yaml`, with budget cap | ✅ on mock data; real X / Bluesky clients and daily scheduling still open |
| 2 | Scout + safety filter | ✅ |
| 3 | Investigator agent: rising / too early / not rising | ✅ |
| 4 | FastAPI + web page | ✅ |
| 5 | Decoder agent + publish, Lifecycle Manager | ✅ Decoder and publish; ✅ Lifecycle Manager (daemon + Improver feedback); next: Improver, Website Manager |
| 6 | Evals and confidence calibration, real numbers in this README | planned |
| 7 | Curator agent that manages the account list (human approval first) | planned |
| 8 | MCP server, more communities, memes | later |

Known gap: inflected forms of one word ('sloptimize' / 'sloptimized') are not merged yet.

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
├── prompts.py      # system prompts (checklist part generated)
├── checklists.py   # YAML checklists -> prompt text + answer schema; startup checks
├── trace_report.py # one term's full story from agent_trace
├── scout_signals.py # the Scout's signals: phrases, counts, novelty (code, before the LLM)
├── scout.py        # Scout: finds candidate terms (one LLM step)
├── safety.py       # word list + LLM safety check
├── agent_loop.py          # the hand-built LangGraph agent loop both agents use
├── investigator.py        # Investigator agent: is it rising?
├── investigator_tools.py  # its tools: history, accounts, questions, replies, web, reference
├── decoder.py             # Decoder agent: what does it mean?
├── decoder_tools.py       # its tools: posts, replies, accounts, web
├── publish.py             # publish: word-list check + daily snapshot
├── lookups.py             # web search, Wikipedia/Wikidata, arXiv: mock + live, cached
├── graph.py        # the daily LangGraph graph
├── api.py          # FastAPI: read-only JSON API + serves the page
├── web/index.html  # the web page (plain HTML + JS)
└── cli.py          # init-db, ping, collect, usage, daily, candidates, scout-eval,
                    #   investigate, decode, investigations, published, lookup, serve
```
