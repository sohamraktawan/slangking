"""The one place that knows about LLM providers.

Agent code calls get_chat_model() and never names a provider, so switching between
Claude, OpenAI and a local model is a single setting (LLM_PROVIDER).
"""

import time
from dataclasses import dataclass, field
from typing import Any, Literal

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel

from slangking.config import Settings, get_settings

Effort = Literal["low", "medium", "high"]


def get_chat_model(settings: Settings | None = None, effort: Effort | None = None) -> BaseChatModel:
    """A chat model for the configured provider.

    effort: how hard Claude thinks before answering (thinking tokens are billed). Only
    Anthropic models support it; other providers ignore it.
    """
    s = settings or get_settings()

    if s.llm_provider == "local":
        # Ollama, LM Studio and llama.cpp all speak the OpenAI API, so we reuse the
        # OpenAI client and point it at the local server. The key is ignored but required.
        return init_chat_model(
            s.model_name, model_provider="openai", base_url=s.llm_base_url, api_key="local"
        )

    key = s.anthropic_api_key if s.llm_provider == "anthropic" else s.openai_api_key
    if key is None:
        env_var = f"{s.llm_provider.upper()}_API_KEY"
        raise RuntimeError(f"LLM_PROVIDER={s.llm_provider} but {env_var} is not set in .env")

    kwargs: dict = {}
    if s.llm_provider == "anthropic" and effort is not None:
        kwargs["output_config"] = {"effort": effort}
    if s.llm_provider == "anthropic" and s.trace_thinking:
        # Adaptive thinking is Claude's default; "summarized" returns the thinking text
        # (the default, "omitted", returns it empty). Same cost either way.
        kwargs["thinking"] = {"type": "adaptive", "display": "summarized"}
    return init_chat_model(
        s.model_name, model_provider=s.llm_provider, api_key=key.get_secret_value(), **kwargs
    )


@dataclass
class StructuredReply:
    parsed: BaseModel | None  # None if the model's answer didn't fit the schema
    input_tokens: int
    output_tokens: int
    latency_ms: int
    raw: Any = field(default=None, repr=False)  # the model's message (thinking blocks, ...)

    @property
    def usage(self) -> dict:
        return {"input_tokens": self.input_tokens, "output_tokens": self.output_tokens}


def ask_structured(
    llm: BaseChatModel, schema: type[BaseModel], system: str, user: str
) -> StructuredReply:
    """Ask for an answer shaped like `schema` (a Pydantic model), plus token usage.

    method="json_schema" constrains the reply to the schema directly. It used about half
    the tokens of "function_calling" in our test, because no tool definition is sent.
    """
    structured = llm.with_structured_output(schema, include_raw=True, method="json_schema")
    start = time.perf_counter()
    result = structured.invoke([("system", system), ("human", user)])
    latency_ms = round((time.perf_counter() - start) * 1000)
    usage = result["raw"].usage_metadata or {}
    return StructuredReply(
        parsed=result["parsed"],
        input_tokens=usage.get("input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
        latency_ms=latency_ms,
        raw=result["raw"],
    )
