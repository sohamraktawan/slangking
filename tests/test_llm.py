from collections.abc import Callable

import pytest
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI

from slangking.config import Settings
from slangking.llm import get_chat_model


def test_anthropic(make_settings: Callable[..., Settings]) -> None:
    s = make_settings(llm_provider="anthropic", anthropic_api_key="fake")
    llm = get_chat_model(s)
    assert isinstance(llm, ChatAnthropic)
    assert llm.model == "claude-haiku-5-5"


def test_openai_with_model_override(make_settings: Callable[..., Settings]) -> None:
    s = make_settings(llm_provider="openai", openai_api_key="fake", llm_model="gpt-4.1-mini")
    llm = get_chat_model(s)
    assert isinstance(llm, ChatOpenAI)
    assert llm.model_name == "gpt-4.1-mini"


def test_local_uses_base_url_and_needs_no_key(make_settings: Callable[..., Settings]) -> None:
    s = make_settings(llm_provider="local")
    llm = get_chat_model(s)
    assert isinstance(llm, ChatOpenAI)
    assert llm.model_name == "llama3.2"
    assert llm.openai_api_base == "http://localhost:11434/v1"


def test_missing_key_gives_clear_error(make_settings: Callable[..., Settings]) -> None:
    s = make_settings(llm_provider="openai")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        get_chat_model(s)


def test_blank_key_in_env_counts_as_missing(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        get_chat_model(Settings(_env_file=None))


def test_effort_is_sent_to_anthropic_only(make_settings: Callable[..., Settings]) -> None:
    claude = get_chat_model(make_settings(anthropic_api_key="fake"), effort="low")
    assert claude.output_config == {"effort": "low"}
    gpt = get_chat_model(make_settings(llm_provider="openai", openai_api_key="fake"), effort="low")
    assert isinstance(gpt, ChatOpenAI)  # no error: other providers just ignore effort


def test_safety_model_override(make_settings: Callable[..., Settings]) -> None:
    s = make_settings(safety_llm_provider="local", safety_llm_model="safety-slm")
    assert (s.llm_provider, s.model_name) == ("anthropic", "claude-haiku-5-5")
    assert (s.for_safety().llm_provider, s.for_safety().model_name) == ("local", "safety-slm")
