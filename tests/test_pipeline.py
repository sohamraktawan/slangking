import json
from datetime import date, timedelta

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableLambda

from slangking.graph import build_graph
from slangking.graph.nodes import collect_posts, make_scout_router
from slangking.schemas import CandidateList, DecodedList, DecodedSlang, SlangCandidate
from slangking.tools.x_api import SEARCH_TOOL_NAME, make_x_search_tool


class ScriptedLLM(GenericFakeChatModel):
    """Calls the search tool once, then 'finds' two slang terms in the mock posts."""

    def bind_tools(self, tools, **kw):
        return self

    def with_structured_output(self, schema, **kw):
        if schema is CandidateList:
            return RunnableLambda(
                lambda _: CandidateList(
                    candidates=[
                        SlangCandidate(term="Aura Farming", post_ids=["1005", "1009", "bogus"]),
                        SlangCandidate(term="rizz", post_ids=["1007"]),
                        SlangCandidate(term="hallucinated", post_ids=["nope"]),
                    ]
                )
            )
        return RunnableLambda(
            lambda _: DecodedList(
                items=[
                    DecodedSlang(
                        term=t,
                        meaning="m",
                        part_of_speech="n",
                        vibe="ironic",
                        example="e",
                        confidence=0.9,
                    )
                    for t in ("aura farming", "rizz")
                ]
            )
        )


def _scripted():
    call = {"name": SEARCH_TOOL_NAME, "args": {"query": "q"}, "id": "1"}
    return ScriptedLLM(messages=iter([AIMessage("", tool_calls=[call]), AIMessage("done")]))


def test_mock_search_tool_returns_posts(settings):
    out = json.loads(make_x_search_tool(settings).invoke({"query": "rizz"}))
    assert len(out) > 5 and {"id", "text", "likes"} <= out[0].keys()


def test_collect_dedupes_and_skips_errors():
    payload = json.dumps([{"id": "1", "text": "a"}, {"id": "2", "text": "b"}])
    msgs = [
        ToolMessage(payload, tool_call_id="t1", name=SEARCH_TOOL_NAME),
        ToolMessage(payload, tool_call_id="t2", name=SEARCH_TOOL_NAME),
        ToolMessage(json.dumps({"error": "429"}), tool_call_id="t3", name=SEARCH_TOOL_NAME),
    ]
    assert [p.id for p in collect_posts({"messages": msgs})["posts"]] == ["1", "2"]


def test_scout_router_caps_rounds():
    call = AIMessage("", tool_calls=[{"name": SEARCH_TOOL_NAME, "args": {}, "id": "x"}])
    route = make_scout_router(max_rounds=2)
    assert route({"messages": [call]}) == "tools"
    assert route({"messages": [call, call, call]}) == "collect"
    assert route({"messages": [AIMessage("done")]}) == "collect"


def test_daily_runs_flag_term_before_it_goes_mainstream(settings, store):
    """Day 1 discovers terms with the agent; later days only re-measure (no LLM)."""
    start = date(2026, 11, 24)
    graph = build_graph(settings, store=store, llm=_scripted())
    out = graph.invoke({"as_of": start, "discover": True, "messages": [HumanMessage("go")]})
    assert {d.term for d in out["decoded"]} == {"aura farming", "rizz"}
    assert store.get("rizz").status == "mainstream"  # already big: not a catch
    assert store.get("hallucinated") is None

    measure_only = build_graph(settings, store=store, llm=_scripted())
    for i in range(1, 21):
        measure_only.invoke({"as_of": start + timedelta(days=i), "discover": False})

    rec = store.get("aura farming")
    assert rec.first_flagged is not None and rec.mainstream_at is not None
    assert rec.first_flagged < rec.mainstream_at
    st = store.lead_time_stats()
    assert st.flagged == 1 and st.went_mainstream == 1 and st.avg_lead_days >= 5
