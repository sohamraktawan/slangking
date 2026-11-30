# SlangKing

SlangKing reads X and Bluesky every day, starting with AI Twitter plus general "what does X mean" searches, and flags rising slang terms, so users know them before the majority of people do. It tracks each term's lifecycle and discards terms that never take off.

Full design: see `docs/DESIGN.md`. Read it before any bigger change.

## How we work
- Build in stages (see "Stages" in docs/DESIGN.md). Only work on the current stage unless asked.
- Use plan mode for anything bigger than a small fix. Propose the plan, wait for approval.
- After each step, explain what you built and why in simple terms. The owner (Soham) must be able to explain every part of this code in a job interview.
- Small, readable code over clever code. No unnecessary abstractions.
- Never commit secrets. API keys live only in `.env` (gitignored); keep `.env.example` up to date.

## Current stage
Stage 1: Collector. Done with mock sources (`USE_MOCK_SOURCES=true`); still to do: real X and Bluesky clients (implement `Source` in `sources/`) once keys exist, and daily scheduling. Stage 0 is done. (Update this line as stages are completed.)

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
- Not everything is an agent. Collector, safety filter and scoring are plain code. Only parts that make decisions (Investigator, Skeptic) are LangGraph agents.
- Every X API call costs money. All X calls go through one client that enforces a daily budget cap and logs usage.
- Safety filter runs before any term or example post reaches the database's public tables or the website: no sexual content, slurs or hate terms.
- Agents get a per-term post budget and must decide when they have enough evidence.
