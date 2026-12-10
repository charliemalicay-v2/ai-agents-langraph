"""Confirms the subgraph + interrupt() design the rest of the build relies on:
(a) a pause inside a subgraph invoked from a parent node adds no extra parent checkpoint,
(b) the pending payload is readable from the parent via state.interrupts,
(c) Command(resume=...) does not re-run the subgraph's earlier completed node,
(d) update_state while paused clears the interrupt and the subgraph never runs again,
(e) get_state_history(cfg) lists only parent-namespace checkpoints.
"""

import operator
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


class SubState(TypedDict):
    turns: int
    log: Annotated[list[str], operator.add]


class ParentState(TypedDict):
    count: Annotated[int, operator.add]
    last_step: str


def _build(agent_calls: list[int]):
    def sub_agent(state: SubState):
        agent_calls.append(state["turns"])
        return {"turns": state["turns"] + 1}

    def sub_search(state: SubState):
        decision = interrupt({"turn": state["turns"], "note": "approve?"})
        return {"log": [f"searched:{decision}"]}

    def sub_route(state: SubState):
        return END if state["turns"] >= 2 else "search"

    sub = (
        StateGraph(SubState)
        .add_node("agent", sub_agent)
        .add_node("search", sub_search)
        .add_edge(START, "agent")
        .add_conditional_edges("agent", sub_route, {"search": "search", END: END})
        .add_edge("search", "agent")
        .compile()
    )

    def wrap(state: ParentState):
        out = sub.invoke({"turns": 0, "log": []})
        return {"count": 1, "last_step": f"wrap:{out['log']}"}

    def other(state: ParentState):
        return {"count": 1, "last_step": "other"}

    parent = (
        StateGraph(ParentState)
        .add_node("wrap", wrap)
        .add_node("other", other)
        .add_edge(START, "wrap")
        .add_edge("wrap", "other")
        .add_edge("other", END)
        .compile(checkpointer=InMemorySaver())
    )
    return parent


def test_subgraph_interrupt_design():
    agent_calls: list[int] = []
    parent = _build(agent_calls)
    cfg = {"configurable": {"thread_id": "t0"}}

    parent.invoke({"count": 0, "last_step": ""}, cfg, interrupt_after=["wrap", "other"])
    state = parent.get_state(cfg)

    # (b) payload is readable from the parent
    assert len(state.interrupts) == 1
    assert state.interrupts[0].value == {"turn": 1, "note": "approve?"}

    # (e) only parent-namespace checkpoints appear in history
    history = list(parent.get_state_history(cfg))
    assert len(history) == 2

    parent.invoke(Command(resume="pizza"), cfg, interrupt_after=["wrap", "other"])

    # (c) the subgraph's 'agent' node ran once before the pause, once after resume
    assert agent_calls == [0, 1]

    # (a) no extra parent checkpoint from the pause itself
    history2 = list(parent.get_state_history(cfg))
    assert len(history2) == 3
    assert history2[0].values["last_step"] == "wrap:['searched:pizza']"


def test_update_state_clears_pending_interrupt_without_rerunning_subgraph():
    agent_calls: list[int] = []
    parent = _build(agent_calls)
    cfg = {"configurable": {"thread_id": "t1"}}

    parent.invoke({"count": 0, "last_step": ""}, cfg, interrupt_after=["wrap", "other"])
    assert len(parent.get_state(cfg).interrupts) == 1

    # (d) edit the record instead of resuming
    parent.update_state(cfg, {"count": 1, "last_step": "wrap:forced"}, as_node="wrap")
    state = parent.get_state(cfg)
    assert state.interrupts == ()
    assert state.next == ("other",)

    parent.invoke(None, cfg, interrupt_after=["wrap", "other"])
    # the subgraph's agent node ran once (before the pause) and never again
    assert agent_calls == [0]
