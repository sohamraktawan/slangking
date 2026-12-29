"""Runtime settings, read from environment variables and the .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["anthropic", "openai", "local"]

# Model used when LLM_MODEL is not set.
DEFAULT_MODELS: dict[str, str] = {
    "anthropic": "claude-haiku-5-5",
    "openai": "gpt-4.1-mini",
    "local": "llama3.2",
}


class Settings(BaseSettings):
    # env_ignore_empty: a blank line like `OPENAI_API_KEY=` counts as "not set".
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    # --- LLM ---
    llm_provider: Provider = "anthropic"
    llm_model: str | None = None  # None = DEFAULT_MODELS[llm_provider]
    llm_base_url: str = "http://localhost:11434/v1"  # local server (Ollama's default)
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    # Claude thinks either way (billed the same); this only returns a readable summary of it,
    # saved in agent_trace so you can read each agent's reasoning. Anthropic only.
    trace_thinking: bool = True

    # --- Sources ---
    # Where posts come from. mock = fake deterministic posts (both platforms or neither);
    # off = no data from that platform; live = the real API.
    x_source: Literal["mock", "off"] = "mock"  # live X client: not built yet
    bluesky_source: Literal["mock", "live"] = "mock"
    bluesky_handle: str | None = None  # only needed if Bluesky refuses calls without a login
    bluesky_app_password: SecretStr | None = None  # an app password, never the real one
    bluesky_count_pages_per_day: int = Field(default=1, ge=1)  # 100 posts a page; caps counts
    communities_path: Path = Path("config/communities.yaml")
    x_daily_post_cap: int = Field(default=1000, ge=0)  # hard cap across all communities
    x_cost_per_post: float = Field(default=0.0, ge=0)  # set from your X plan's pricing
    bluesky_daily_post_cap: int = Field(default=1000, ge=0)  # free, but stay polite

    # --- Scout + safety (Stage 2) ---
    scout_batch_size: int = Field(default=150, ge=1)  # posts per Scout LLM call
    max_candidates_per_day: int = Field(default=30, ge=1)  # bounds Stage 3 cost
    blocklist_path: Path = Path("config/blocklist.txt")
    # Optional: a different model for the safety check (e.g. a fine-tuned local SLM later).
    safety_llm_provider: Provider | None = None
    safety_llm_model: str | None = None

    # --- Checklists (Scout + Investigator) ---
    # Versioned YAML checklists; knob values (guide values, not rules) in one file.
    scout_checklist: Path = Path("config/checklists/scout_v1.yaml")
    investigator_checklist: Path = Path("config/checklists/investigator_v2.yaml")
    knobs_path: Path = Path("config/knobs.yaml")

    # --- Investigator: is it rising slang? ---
    # Budgets only (cost caps). There are no decision thresholds: code measures, the agent
    # decides.
    max_investigations_per_day: int = Field(default=10, ge=0)  # bounds daily LLM cost
    investigator_posts_per_term: int = Field(default=60, ge=1)  # posts it may sample
    investigator_max_rounds: int = Field(default=4, ge=1)  # LLM turns per term
    history_max_days: int = Field(default=28, ge=1)  # how far back its tools may look

    # --- Decoder: what does it mean? ---
    max_decodes_per_day: int = Field(default=10, ge=0)
    decoder_posts_per_term: int = Field(default=40, ge=1)
    decoder_max_rounds: int = Field(default=5, ge=1)

    # --- Lifecycle Manager: re-checks watched (rising) terms, once a day ---
    lifecycle_checklist: Path = Path("config/checklists/lifecycle_v1.yaml")
    max_lifecycle_checks_per_day: int = Field(default=10, ge=0)  # bounds daily LLM cost
    lifecycle_posts_per_term: int = Field(default=60, ge=1)  # like the Investigator's
    lifecycle_max_rounds: int = Field(default=4, ge=1)
    lifecycle_hour: int = Field(default=6, ge=0, le=23)  # daemon: run each day from this hour

    # --- Lookups (web search, Wikipedia/Wikidata, arXiv) ---
    lookups: Literal["mock", "live"] = "mock"  # live web search is paid (~$0.01 each)
    lookup_cache_days: int = Field(default=7, ge=-1)  # -1 = no cache
    web_max_searches: int = Field(default=1, ge=1)  # web searches per lookup
    # Paid web searches per term and day, both agents together (cached ones are free).
    # Requests over the cap are refused and logged in web_searches for review.
    web_searches_per_term: int = Field(default=3, ge=0)
    web_domains_path: Path = Path("config/web_domains.txt")

    # LangChain reads this env var itself; mirrored here only so live runs can refuse it:
    # traces hold real posts and handles, and would go to LangSmith's servers.
    langsmith_tracing: bool = False

    # --- Storage ---
    db_path: Path = Path("data/slangking.db")

    @model_validator(mode="after")
    def _no_mixing(self) -> "Settings":
        """Fake and real posts must never share a database: mock means mock everywhere."""
        if (self.x_source == "mock") != (self.bluesky_source == "mock"):
            raise ValueError(
                f"X_SOURCE={self.x_source} with BLUESKY_SOURCE={self.bluesky_source} mixes "
                "mock and real data. Use both mock, or X_SOURCE=off with BLUESKY_SOURCE=live."
            )
        if self.bluesky_source == "live" and self.langsmith_tracing:
            raise ValueError(
                "LANGSMITH_TRACING with real data would send posts and handles to LangSmith. "
                "Turn it off for live runs (or use mock sources)."
            )
        if self.bluesky_source == "live" and self.lookups == "mock":
            raise ValueError(
                "BLUESKY_SOURCE=live needs LOOKUPS=live: mock web pages must not be saved "
                "for real words."
            )
        return self

    @property
    def use_mock_sources(self) -> bool:
        return self.bluesky_source == "mock"

    @property
    def model_name(self) -> str:
        return self.llm_model or DEFAULT_MODELS[self.llm_provider]

    def for_safety(self) -> "Settings":
        """These settings, switched to the safety model if one is configured."""
        if self.safety_llm_provider:
            return self.model_copy(
                update={
                    "llm_provider": self.safety_llm_provider,
                    "llm_model": self.safety_llm_model,
                }
            )
        if self.safety_llm_model:
            return self.model_copy(update={"llm_model": self.safety_llm_model})
        return self

    @property
    def database(self) -> Path:
        """Mock runs use their own file, so fake posts never mix with real data."""
        return self.db_path.with_suffix(".mock.db") if self.use_mock_sources else self.db_path


@lru_cache
def get_settings() -> Settings:
    return Settings()
