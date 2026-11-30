"""A fake chat model for tests: no network, no cost, predictable answers."""

from collections.abc import Callable

from langchain_core.messages import AIMessage


class FakeLLM:
    """Mimics llm.with_structured_output(..., include_raw=True).invoke(messages).

    `answer` gets the user message text and returns the parsed Pydantic object
    (or None to simulate an answer that didn't fit the schema).
    """

    def __init__(self, answer: Callable[[str], object]):
        self.answer = answer
        self.prompts: list[str] = []

    def with_structured_output(self, schema, **kwargs) -> "FakeLLM":
        return self

    def invoke(self, messages) -> dict:
        user_text = messages[-1][1]
        self.prompts.append(user_text)
        raw = AIMessage(
            "", usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110}
        )
        return {"raw": raw, "parsed": self.answer(user_text), "parsing_error": None}
