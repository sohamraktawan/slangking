"""Runtime configuration loaded from environment variables / .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["anthropic", "openai"]

DEFAULT_MODELS: dict[str, str] = {
    "anthropic": "claude-sonnet-5-5",
    "openai": "gpt-4.1",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- LLM ("brains") ---
    llm_provider: Provider = "anthropic"
    llm_model: str | None = None  # falls back to DEFAULT_MODELS[llm_provider]
    llm_temperature: float | None = None  # None = provider default
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None

    # --- X developer API ---
    x_bearer_token: SecretStr | None = None
    x_api_base_url: str = "https://api.x.com/2"
    x_use_mock: bool = False  # bundled sample posts + simulated volumes, no X calls
    x_max_results: int = Field(default=25, ge=10, le=100)
    x_lang: str | None = "en"

    # --- Storage ---
    db_path: Path = Path("data/slangking.db")

    # --- Discovery agent ---
    max_search_rounds: int = Field(default=3, ge=1)
    max_tracked_terms: int = Field(default=200, ge=1)  # caps X counts calls per day

    # --- Trend detection ---
    recent_days: int = Field(default=3, ge=1)  # window compared against the days before it
    rising_growth: float = Field(default=2.0, gt=1)  # recent avg / baseline avg to flag
    min_daily_volume: int = Field(default=20, ge=0)  # ignore terms quieter than this
    mainstream_daily_volume: int = Field(default=2000, ge=1)  # "mainstream" threshold

    @property
    def database(self) -> Path:
        """Mock runs use a separate DB so simulated data never mixes with real history."""
        return self.db_path.with_suffix(".mock.db") if self.x_use_mock else self.db_path

    @property
    def model_name(self) -> str:
        return self.llm_model or DEFAULT_MODELS[self.llm_provider]


@lru_cache
def get_settings() -> Settings:
    return Settings()
