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


_ids = iter(range(1_000_000))


def tool_call(name: str, **args) -> dict:
    return {"name": name, "args": args, "id": f"call_{next(_ids)}", "type": "tool_call"}


class ScriptedAgentLLM:
    """A fake tool-calling LLM: returns the scripted AIMessages in order.

    Script items are lists of tool calls (the agent wants tools) or a string (it's done).
    After the script runs out it just says "done".
    """

    def __init__(self, *script):
        self.script = list(script)
        self.calls = 0

    def bind_tools(self, tools) -> "ScriptedAgentLLM":
        self.tool_names = [t.name for t in tools]
        return self

    def invoke(self, messages) -> AIMessage:
        self.calls += 1
        step = self.script.pop(0) if self.script else "done"
        usage = {"input_tokens": 200, "output_tokens": 20, "total_tokens": 220}
        if isinstance(step, str):
            return AIMessage(step, usage_metadata=usage)
        return AIMessage("", tool_calls=step, usage_metadata=usage)
