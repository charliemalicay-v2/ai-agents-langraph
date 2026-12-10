"""C4b 5-turn cap, C5b approved-only, the Lesson 3 guard, and no re-execution on resume."""

from writer.core import WriterApp
from writer.models import OllamaProvider  # noqa: F401 (not used, kept for parity with other test modules)
from .stand_ins import StandInProvider


def test_c5b_pauses_before_search_and_only_approved_queries_run(spy_search):
    app = WriterApp(StandInProvider(), spy_search, approver=None)

    events = list(app.start_stream("Pizza Shop", stop_after=set()))
    approvals = [e for e in events if e.kind == "approval"]
    assert len(approvals) == 1
    payload = approvals[0].data
    assert payload["step"] == "research_plan"
    assert payload["turn"] == 1
    assert payload["queries"] == ["oven temperature", "first shop opened", "delivery began"]

    assert spy_search.queries == []
    values, next_step = app.current("0")
    assert values["content"] == []
    assert next_step == "research_plan"

    list(app.approve_stream("0", ["oven temperature", "first shop opened", None]))
    assert spy_search.queries == ["oven temperature", "first shop opened"]

    values, _ = app.current("0")
    tags = [t.split("]")[0].lstrip("[") for t in values["content"]]
    assert tags == ["F1", "F3"]
    assert values["queries"] == ["oven temperature", "first shop opened"]


def test_c5b_edited_query_is_what_gets_searched(spy_search):
    app = WriterApp(StandInProvider(), spy_search, approver=None)
    list(app.start_stream("Pizza Shop", stop_after=set()))
    list(app.approve_stream("0", ["pizza", "first shop opened", None]))
    assert spy_search.queries == ["pizza", "first shop opened"]
    values, _ = app.current("0")
    tags = [t.split("]")[0].lstrip("[") for t in values["content"]]
    assert tags == ["F3", "F4", "F3"]


def test_c4b_agentic_loop_stops_at_five_turns_and_appends_all_results(library_search):
    def approve_all(payload):
        return list(payload["queries"])

    provider = StandInProvider(researcher_mode="always_search")
    app = WriterApp(provider, library_search, approver=approve_all)
    app.start("Pizza Shop", stop_after={"research_plan"})

    researcher_calls = [m for r, m in provider.log if r == "researcher_plan"]
    assert len(researcher_calls) == 5

    values, _ = app.current("0")
    assert values["last_step"] == "research_plan"
    assert values["count"] == 2  # one for planner, one for the whole research_plan step
    # every search result from every one of the 5 turns (3 queries each) was appended to content
    assert len(values["content"]) == 15
    for tag in ("F1", "F3", "F5"):
        assert any(tag in c for c in values["content"])


def test_guard_rejects_unknown_tool_name_without_pausing():
    # build a research graph directly with a model that calls an unknown tool once, then stops
    from langchain_core.messages import AIMessage
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel

    from writer.research import build_research_graph
    from writer.search_local import LibrarySearch
    from writer.settings import LIBRARY_DIR

    class OneBadCallThenStop:
        def __init__(self):
            self.calls = 0

        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            self.calls += 1
            if self.calls == 1:
                return AIMessage(
                    content="",
                    tool_calls=[{"name": "nonexistent_tool", "args": {"query": "x"}, "id": "c1"}],
                )
            return AIMessage(content="done")

    model = OneBadCallThenStop()
    graph = build_research_graph(model, LibrarySearch(LIBRARY_DIR))
    out = graph.invoke(
        {
            "messages": [{"role": "system", "content": "sys"}, {"role": "human", "content": "Pizza Shop"}],
            "step": "research_plan",
            "turns": 0,
            "approved": [],
            "results": [],
            "notices": [],
        }
    )
    assert out["results"] == []
    assert out["approved"] == []
    assert model.calls == 2
    tool_msgs = [m for m in out["messages"] if m.type == "tool"]
    assert any("bad tool name" in m.content for m in tool_msgs)


def test_c3c_search_failure_notice_reaches_the_person_via_writer_app():
    """A failed/refused search is reported to the person (a notice event), not hidden."""
    from writer.search_types import SearchOutcome

    class FailingSearch:
        def search(self, query):
            return SearchOutcome(texts=[], notices=[f"Search refused/failed for '{query}': rate limited"])

    def approve_all(payload):
        return list(payload["queries"])

    app = WriterApp(StandInProvider(), FailingSearch(), approver=approve_all)
    events = list(app.start_stream("Pizza Shop", stop_after={"research_plan"}))
    notices = [e for e in events if e.kind == "notice"]
    assert len(notices) == 3  # one per query in the after-plan default list
    assert all("rate limited" in n.data for n in notices)

    values, _ = app.current("0")
    assert values["content"] == []


def test_modify_and_rewind_clear_pending_approval(spy_search):
    app = WriterApp(StandInProvider(), spy_search, approver=None)
    list(app.start_stream("Pizza Shop", stop_after=set()))
    assert app.pending_approval("0") is not None

    app.modify("0", "plan", "A different plan entirely")
    assert app.pending_approval("0") is None

    events = list(app.continue_stream("0", stop_after=set()))
    approvals = [e for e in events if e.kind == "approval"]
    assert len(approvals) == 1
    assert approvals[0].data["queries"] == ["oven temperature", "first shop opened", "delivery began"]

    hist = app.history("0")
    count1_line = [line for line in hist if line.split(":")[1] == "1"][0]
    snapshot_id = count1_line.split(":")[5]
    app.rewind("0", snapshot_id)
    assert app.pending_approval("0") is None


def test_no_reexecution_researcher_called_exactly_twice_per_step(spy_search):
    app = WriterApp(StandInProvider(), spy_search, approver=None)
    list(app.start_stream("Pizza Shop", stop_after=set()))
    list(app.approve_stream("0", ["oven temperature", "first shop opened", "delivery began"]))
    list(app.continue_stream("0", stop_after=set()))  # runs generate
    list(app.continue_stream("0", stop_after=set()))  # runs reflect
    # now paused again for research_critique's approval
    list(app.approve_stream("0", ["drivers vans", "bread morning"]))

    after_plan_calls = [m for r, m in app.provider.log if r == "researcher_plan"]
    after_critique_calls = [m for r, m in app.provider.log if r == "researcher_critique"]
    assert len(after_plan_calls) == 2  # turn 1 (tool calls) + turn 2 (no tool call, stop)
    assert len(after_critique_calls) == 2
    assert spy_search.queries == [
        "oven temperature",
        "first shop opened",
        "delivery began",
        "drivers vans",
        "bread morning",
    ]
