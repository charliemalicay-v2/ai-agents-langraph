"""The parent graph: the five binding steps (spec 5.2), wired per R1-R9."""

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.config import get_stream_writer

from .prompts import CRITIC_PROMPT, PLAN_PROMPT, RESEARCH_CRITIQUE_PROMPT, RESEARCH_PLAN_PROMPT, WRITER_PROMPT
from .record import RunRecord
from .research import build_research_graph, research_input
from .search_types import SearchBackend


def should_continue(state: RunRecord) -> str:
    return "end" if state["revision_number"] > state["max_revisions"] else "reflect"


def build_graph(provider, search: SearchBackend) -> StateGraph:
    research_plan_graph = build_research_graph(provider.model("researcher_plan"), search)
    research_critique_graph = build_research_graph(provider.model("researcher_critique"), search)

    def planner(state: RunRecord):
        model = provider.model("planner")
        ai = model.invoke([SystemMessage(content=PLAN_PROMPT), HumanMessage(content=state["task"])])
        return {"plan": ai.content, "last_step": "planner", "count": 1}

    def research_plan(state: RunRecord):
        human = f"{state['task']}\n\nHere is my plan:\n\n{state['plan']}"
        inp = research_input("research_plan", RESEARCH_PLAN_PROMPT, human)
        out = research_plan_graph.invoke(inp)
        try:
            writer = get_stream_writer()
            for notice in out["notices"]:
                writer({"notice": notice})
        except RuntimeError:
            pass
        return {
            "content": state["content"] + out["results"],
            "queries": out["approved"],
            "last_step": "research_plan",
            "count": 1,
        }

    def generate(state: RunRecord):
        model = provider.model("writer")
        system = WRITER_PROMPT.format(content="\n\n".join(state["content"]))
        human = f"{state['task']}\n\nHere is my plan:\n\n{state['plan']}"
        ai = model.invoke([SystemMessage(content=system), HumanMessage(content=human)])
        return {
            "draft": ai.content,
            "revision_number": state["revision_number"] + 1,
            "last_step": "generate",
            "count": 1,
        }

    def reflect(state: RunRecord):
        model = provider.model("critic")
        ai = model.invoke([SystemMessage(content=CRITIC_PROMPT), HumanMessage(content=state["draft"])])
        return {"critique": ai.content, "last_step": "reflect", "count": 1}

    def research_critique(state: RunRecord):
        inp = research_input("research_critique", RESEARCH_CRITIQUE_PROMPT, state["critique"])
        out = research_critique_graph.invoke(inp)
        try:
            writer = get_stream_writer()
            for notice in out["notices"]:
                writer({"notice": notice})
        except RuntimeError:
            pass
        return {
            "content": state["content"] + out["results"],
            "last_step": "research_critique",
            "count": 1,
        }

    graph = StateGraph(RunRecord)
    graph.add_node("planner", planner)
    graph.add_node("research_plan", research_plan)
    graph.add_node("generate", generate)
    graph.add_node("reflect", reflect)
    graph.add_node("research_critique", research_critique)

    graph.add_edge(START, "planner")
    graph.add_edge("planner", "research_plan")
    graph.add_edge("research_plan", "generate")
    graph.add_conditional_edges("generate", should_continue, {"end": END, "reflect": "reflect"})
    graph.add_edge("reflect", "research_critique")
    graph.add_edge("research_critique", "generate")

    return graph
