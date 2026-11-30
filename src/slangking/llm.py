"""Provider-agnostic chat model factory (Claude or OpenAI) via LangChain."""

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from slangking.config import Settings, get_settings


def get_chat_model(settings: Settings | None = None) -> BaseChatModel:
    s = settings or get_settings()
    key = s.anthropic_api_key if s.llm_provider == "anthropic" else s.openai_api_key
    if key is None:
        env_var = f"{s.llm_provider.upper()}_API_KEY"
        raise RuntimeError(f"LLM_PROVIDER={s.llm_provider} but {env_var} is not set.")

    kwargs: dict = {"api_key": key.get_secret_value()}
    if s.llm_temperature is not None:
        kwargs["temperature"] = s.llm_temperature
    return init_chat_model(s.model_name, model_provider=s.llm_provider, **kwargs)
