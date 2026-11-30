"""Entry point for LangGraph Studio / `langgraph dev` (see langgraph.json).

Studio input example: {"as_of": "2026-12-01", "messages": [{"role": "user", "content": "go"}]}
"""

from slangking.graph.builder import build_graph

graph = build_graph()
