"""Assembles the daily SlangKing LangGraph.

START ─┬─> scout <-> tools ─> collect ─> extract ─> decode ─┬─> measure ─> detect ─> END
       │   (discovery agent, LLM + X search tool)            │   (X volumes, trend logic)
       └──────────────── discover=False ─────────────────────┘
"""

from functools import cache

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode

from slangking.config import Settings, get_settings
from slangking.detector import Thresholds
from slangking.graph import nodes
from slangking.graph.state import DailyState
from slangking.llm import get_chat_model
from slangking.store import Store
from slangking.tools.x_api import VolumeCounter, make_volume_counter, make_x_search_tool


def build_graph(
    settings: Settings | None = None,
    store: Store | None = None,
    llm: BaseChatModel | None = None,
    tools: list[BaseTool] | None = None,
    counter: VolumeCounter | None = None,
) -> CompiledStateGraph:
    s = settings or get_settings()
    store = store or Store(s.database)
    tools = tools or [make_x_search_tool(s)]
    counter = counter or make_volume_counter(s)
    get_llm = (lambda: llm) if llm else cache(lambda: get_chat_model(s))  # lazy: no key needed
    th = Thresholds.from_settings(s)

    g = StateGraph(DailyState)
    g.add_node("scout", nodes.make_scout_node(get_llm, tools, s.max_search_rounds))
    g.add_node("tools", ToolNode(tools))
    g.add_node("collect", nodes.collect_posts)
    g.add_node("extract", nodes.make_extract_node(get_llm, store))
    g.add_node("decode", nodes.make_decode_node(get_llm, store))
    g.add_node("measure", nodes.make_measure_node(store, counter, s.max_tracked_terms))
    g.add_node("detect", nodes.make_detect_node(store, th, s.max_tracked_terms))

    g.add_conditional_edges(START, nodes.route_start, ["scout", "measure"])
    g.add_conditional_edges(
        "scout", nodes.make_scout_router(s.max_search_rounds), ["tools", "collect"]
    )
    g.add_edge("tools", "scout")
    g.add_conditional_edges("collect", nodes.route_after_collect, ["extract", "measure"])
    g.add_conditional_edges("extract", nodes.route_after_extract, ["decode", "measure"])
    g.add_edge("decode", "measure")
    g.add_edge("measure", "detect")
    g.add_edge("detect", END)
    return g.compile()
