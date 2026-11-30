"""The one place that knows about LLM providers.

Agent code calls get_chat_model() and never names a provider, so switching between
Claude, OpenAI and a local model is a single setting (LLM_PROVIDER).
"""

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from slangking.config import Settings, get_settings


def get_chat_model(settings: Settings | None = None) -> BaseChatModel:
    s = settings or get_settings()
    kwargs: dict = {}
    if s.llm_temperature is not None:
        kwargs["temperature"] = s.llm_temperature

    if s.llm_provider == "local":
        # Ollama, LM Studio and llama.cpp all speak the OpenAI API, so we reuse the
        # OpenAI client and point it at the local server. The key is ignored but required.
        return init_chat_model(
            s.model_name,
            model_provider="openai",
            base_url=s.llm_base_url,
            api_key="local",
            **kwargs,
        )

    key = s.anthropic_api_key if s.llm_provider == "anthropic" else s.openai_api_key
    if key is None:
        env_var = f"{s.llm_provider.upper()}_API_KEY"
        raise RuntimeError(f"LLM_PROVIDER={s.llm_provider} but {env_var} is not set in .env")
    return init_chat_model(
        s.model_name, model_provider=s.llm_provider, api_key=key.get_secret_value(), **kwargs
    )
