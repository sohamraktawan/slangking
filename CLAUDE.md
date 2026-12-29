# SlangKing

SlangKing reads X and Bluesky every day, starting with AI Twitter plus general "what does X mean" searches, and flags rising slang terms, so users know them before the majority of people do. It tracks each term's lifecycle and discards terms that never take off.

Full design: see `docs/DESIGN.md`. Read it before any bigger change.
How the code is built: `docs/ARCHITECTURE.md`. Keep it up to date when a stage changes the architecture.

## How we work
- Build in stages (see "Stages" in docs/DESIGN.md). Only work on the current stage unless asked.
- Use plan mode for anything bigger than a small fix. Propose the plan, wait for approval.
- After each step, explain what you built and why in simple terms. The owner (Soham) must be able to explain every part of this code in a job interview.
- Small, readable code over clever code. No unnecessary abstractions.
- Never commit secrets. API keys live only in `.env` (gitignored); keep `.env.example` up to date.

## Current stage
Stage 5: the pipeline is collector → Scout → safety → Investigator (is it rising? rising / too_early / not_rising) → Decoder (what does it mean?) → publish → website, done on mock data. The Scout and Investigator answer YAML checklists (now `scout_v1` + `investigator_v2`); every agent step is traced in `agent_trace` (see docs/experiments/2026-12-checklists-v2). The Lifecycle Manager is built (`lifecycle.py`): every term marked rising joins a watchlist; a daemon (`slangking lifecycle daemon`) re-checks due terms once a day as an agent with its own checklist (`lifecycle_v1`), and exits are took_off / dead / false_alarm; everything that happens is written to `lifecycle_feedback`, the Improver's inbox. Next (only when asked): Improver (reads `lifecycle_feedback`), Website Manager. Real Bluesky is live (`BLUESKY_SOURCE=live`, X off): the collector reads curated accounts only, and the agents use their own Bluesky tools (`bluesky_tools.py`) that search all of Bluesky. Still open: real X client and daily scheduling (Stage 1); tune SCOUT_BATCH_SIZE on real posts; evals and confidence calibration (Stage 6); name variants by inflection ('sloptimize' / 'sloptimized') are not merged. (Update this line as stages are completed.)

## Tech stack
- Python 3.11+
- LangGraph for agents (each agent is a subgraph; one main graph connects them), LangChain for model and tool interfaces
- Model-agnostic LLM layer: switch provider and model (Anthropic, OpenAI, local) with one config value, never hardcode a provider in agent code
- Pydantic for all structured LLM outputs
- SQLite for storage at first (keep it easy to move to Postgres later)
- FastAPI for the API, a simple web page for the frontend
- LangSmith for tracing
- pytest for tests

## Key rules
- Not everything is an agent. Collector and publish are plain code; the Scout is a single LLM step. Only parts that make decisions (Investigator, Decoder) are LangGraph agents; both run the shared loop in `agent_loop.py` and answer through a tool call.
- No hard-coded decision rules (like "3 days / 5 accounts"): code measures (counts, shares, pages, papers), agents decide. Budgets are cost caps, not decision rules.
- The Scout and the Investigator answer versioned YAML checklists (`config/checklists/`). Knob values live only in `config/knobs.yaml`: they are guide values shown to the agent, never applied by code. Prompt text and answer schemas are generated from the YAML; every answer is logged in `checklist_runs` with the checklist and knob versions.
- Use Haiku sparingly. Mock data and mock lookups are plain code: never an LLM.
- Every X API call costs money. All X calls go through one client that enforces a daily budget cap and logs usage.
- Safety filter runs before any term or example post reaches the database's public tables or the website: no sexual content, slurs or hate terms. It is a word list plus one LLM check per day (Haiku now, a fine-tuned small model later); every verdict is saved in `safety_checks`.
- Agents get a per-term budget (posts, tool rounds, up to 3 paid web searches shared by both agents; requests over the cap are logged for review) and must decide when they have enough evidence.
- Never trust the LLM where code can check: counts come from code, examples are written by the Decoder, each based on a post it read and checked not to copy it, sources must be URLs a tool returned, public text never names an account.
