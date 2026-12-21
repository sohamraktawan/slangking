"""Runtime settings, read from environment variables and the .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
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
    use_mock_sources: bool = True  # fake X/Bluesky posts until real keys are set up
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

    # --- Lookups (web search, Wikipedia/Wikidata, arXiv) ---
    lookups: Literal["mock", "live"] = "mock"  # live web search is paid (~$0.01 each)
    lookup_cache_days: int = Field(default=7, ge=-1)  # -1 = no cache
    web_max_searches: int = Field(default=1, ge=1)  # web searches per lookup
    web_domains_path: Path = Path("config/web_domains.txt")

    # --- Storage ---
    db_path: Path = Path("data/slangking.db")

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
