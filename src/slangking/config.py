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

    # --- Investigator (Stage 3) ---
    investigator_posts_per_term: int = Field(default=40, ge=1)  # reading budget per term
    investigator_max_rounds: int = Field(default=5, ge=1)  # max tool-calling rounds per term
    max_reviews_per_day: int = Field(default=10, ge=0)  # new terms through the debate per day
    # A term is only debated once it has some evidence: on day 1 every new term has just
    # 2-3 accounts and looks like "one person's catchphrase".
    review_min_days: int = Field(default=3, ge=1)
    review_min_accounts: int = Field(default=5, ge=1)

    # --- Verifier (Stage 5) ---
    verifier_mode: Literal["agent", "fixed", "none"] = "agent"  # evaluation switch
    verifier_lookups: Literal["mock", "live"] = "mock"  # web / Wikipedia / arXiv: fake or real
    verifier_max_tool_calls: int = Field(default=6, ge=0)  # per term
    verifier_fresh_posts: int = Field(default=20, ge=1)  # per term
    verifier_max_cost_usd: float = Field(default=0.03, ge=0)  # per term (LLM + searches)
    verifier_max_rounds: int = Field(default=4, ge=1)  # LLM turns in the agent loop
    reinvestigate_max: int = Field(default=1, ge=0)  # targeted re-checks per term
    # Mandatory check: share of usage posts from the top 3 accounts. Above this is fatal.
    concentration_max_top3: float = Field(default=0.60, gt=0, le=1)
    # Tool thresholds
    web_pages_fatal: int = Field(default=3, ge=1)  # explainer pages for this meaning
    arxiv_weak: int = Field(default=3, ge=1)  # papers mentioning the term
    arxiv_fatal: int = Field(default=20, ge=1)
    fresh_min_posts: int = Field(default=5, ge=1)
    meaning_fit_min: float = Field(default=0.5, ge=0, le=1)
    meaning_consistency_min: float = Field(default=0.7, ge=0, le=1)  # share using the top sense
    lookup_cache_days: int = Field(default=7, ge=0)
    web_max_searches: int = Field(default=1, ge=1)  # web searches per lookup
    web_domains_path: Path = Path("config/web_domains.txt")
    # Prices, for the per-term cost budget (Claude Haiku 5.5 and web search, 2026-12-01)
    llm_input_usd_per_mtok: float = 0.10
    llm_output_usd_per_mtok: float = 0.50
    web_search_usd: float = 0.01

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
