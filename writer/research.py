"""The research subgraph: an agentic search loop (C4b) with a query-approval pause
before every search (C5b). Invoked by the parent graph's research_plan /
research_critique wrapper nodes; its own state is separate from RunRecord."""

import operator
from typing import Annotated, Optional, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import interrupt

from .search_types import SearchBackend
from .settings import RESEARCH_MAX_TURNS, RESULTS_PER_QUERY


class ResearchState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    step: str
    turns: int
    approved: Annotated[list[str], operator.add]
    results: Annotated[list[str], operator.add]
    notices: Annotated[list[str], operator.add]


@tool
def web_search(query: str) -> str:
    """Search the web for information relevant to the blog post."""
    # Never actually called: the "search" node intercepts and answers every
    # web_search tool call itself, after the approval pause.
    raise NotImplementedError


def _query_calls(ai: AIMessage) -> list[dict]:
    return [c for c in (ai.tool_calls or [])]


def _is_valid_call(call: dict) -> bool:
    return (
        call.get("name") == "web_search"
        and isinstance(call.get("args"), dict)
        and isinstance(call["args"].get("query"), str)
        and call["args"]["query"].strip() != ""
    )


def build_research_graph(model, search_backend: SearchBackend):
    bound_model = model.bind_tools([web_search])

    def agent(state: ResearchState):
        ai = bound_model.invoke(state["messages"])
        return {"messages": [ai], "turns": state["turns"] + 1}

    def route_after_agent(state: ResearchState):
        last = state["messages"][-1]
        calls = _query_calls(last) if isinstance(last, AIMessage) else []
        if not calls:
            return END
        if not any(_is_valid_call(c) for c in calls):
            return "reject_tools"
        return "search"

    def reject_tools(state: ResearchState):
        last = state["messages"][-1]
        tool_messages = []
        for call in _query_calls(last):
            if call.get("name") != "web_search":
                text = "bad tool name, retry"
            else:
                text = "bad arguments, retry"
            tool_messages.append(ToolMessage(content=text, tool_call_id=call["id"]))
        return {"messages": tool_messages}

    def search_node(state: ResearchState):
        last = state["messages"][-1]
        calls = _query_calls(last)
        proposed = [c["args"]["query"] for c in calls if _is_valid_call(c)]

        decisions = interrupt(
            {
                "step": state["step"],
                "turn": state["turns"],
                "queries": proposed,
                "results_so_far": len(state["results"]),
            }
        )
        if decisions is None:
            decisions = list(proposed)

        tool_messages = []
        approved: list[str] = []
        results: list[str] = []
        notices: list[str] = []
        valid_idx = 0
        for call in calls:
            if not _is_valid_call(call):
                tool_messages.append(
                    ToolMessage(content="bad arguments, retry", tool_call_id=call["id"])
                )
                continue
            decision = decisions[valid_idx] if valid_idx < len(decisions) else None
            valid_idx += 1
            query = call["args"]["query"]
            if not decision:
                tool_messages.append(
                    ToolMessage(
                        content="(no results: query dropped by reviewer, not searched)",
                        tool_call_id=call["id"],
                    )
                )
                continue
            q = decision if isinstance(decision, str) else query
            outcome = search_backend.search(q)
            texts = outcome.texts[:RESULTS_PER_QUERY]
            approved.append(q)
            results.extend(texts)
            notices.extend(outcome.notices)
            tool_messages.append(
                ToolMessage(
                    content="\n\n".join(texts) if texts else "No results found.",
                    tool_call_id=call["id"],
                )
            )

        return {
            "messages": tool_messages,
            "approved": approved,
            "results": results,
            "notices": notices,
        }

    def route_after_search(state: ResearchState):
        return END if state["turns"] >= RESEARCH_MAX_TURNS else "agent"

    graph = (
        StateGraph(ResearchState)
        .add_node("agent", agent)
        .add_node("reject_tools", reject_tools)
        .add_node("search", search_node)
        .add_edge(START, "agent")
        .add_conditional_edges(
            "agent", route_after_agent, {"reject_tools": "reject_tools", "search": "search", END: END}
        )
        .add_conditional_edges("reject_tools", route_after_search, {"agent": "agent", END: END})
        .add_conditional_edges("search", route_after_search, {"agent": "agent", END: END})
        .compile()
    )
    return graph


def research_input(step: str, system_prompt: str, human_content: str) -> dict:
    """Pure: builds the initial state for one research-step invocation."""
    return {
        "messages": [SystemMessage(content=system_prompt), {"role": "human", "content": human_content}],
        "step": step,
        "turns": 0,
        "approved": [],
        "results": [],
        "notices": [],
    }
