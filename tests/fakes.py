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


class JudgeLLM(FakeLLM):
    """One fake for the Verifier's small structured calls, answering by prompt content:
    the decision ("Checks:"), meaning fit ("Posts:"), page judging ("Pages:")."""

    def __init__(self, decision=None, fits=None, same_meaning=True, senses=None):
        """decision: one VerifierDecision, or a list (one per Verifier run, in order).
        senses: sense labels to hand out to the posts in turn (None = no labels)."""
        self.decision, self.fits, self.same_meaning = decision, fits, same_meaning
        self.senses = senses
        super().__init__(self._answer)

    def _answer(self, prompt: str):
        import re

        from slangking.schemas import (
            MeaningFit,
            PageJudgement,
            PageJudgements,
            PostFit,
            VerifierDecision,
        )

        if "\nChecks:\n" in prompt:
            if isinstance(self.decision, list):
                return self.decision.pop(0)
            return self.decision or VerifierDecision(verdict="accept", reason="checks are fine")
        if "\nPages:\n" in prompt:
            urls = re.findall(r"^- (\S+) \|", prompt, re.M)
            return PageJudgements(
                pages=[PageJudgement(url=u, same_meaning=self.same_meaning, date="2026-01-01")
                       for u in urls]
            )  # fmt: skip
        numbers = [int(n) for n in re.findall(r"^\[(\d+)\]", prompt, re.M)]
        fits = self.fits if self.fits is not None else 1.0
        cut = round(len(numbers) * fits)
        names = self.senses or []
        return MeaningFit(
            senses=names,
            posts=[
                PostFit(number=n, fits=i < cut, sense=(i % len(names)) + 1 if names else 0)
                for i, n in enumerate(numbers)
            ],
        )
