"""T2-T6, T9, T11, T12, T16 (R1-R12, R16)."""

from writer.record import STEPS


def _last_steps(history_lines):
    # history lines: thread:count:last_step:next:rev:id, latest first
    return [line.split(":")[2] for line in reversed(history_lines)]


def test_t2_starting_record(app):
    app.start("Pizza Shop", stop_after={"planner"})
    values, next_step = app.current("0")
    assert values["task"] == "Pizza Shop"
    assert values["max_revisions"] == 2
    assert values["plan"] == "Plan for Pizza Shop: I. Origins II. Ovens III. Delivery"
    assert values["draft"] == ""
    assert values["critique"] == ""
    assert values["content"] == []
    assert values["queries"] == []
    assert values["last_step"] == "planner"
    assert values["count"] == 1
    assert next_step == "research_plan"


def test_t3_step_order(app):
    app.start("Pizza Shop", stop_after=set())
    values, next_step = app.current("0")
    hist = app.history("0")
    order = _last_steps(hist)
    assert order == ["planner", "research_plan", "generate", "reflect", "research_critique", "generate"]
    assert order.count("planner") == 1
    assert next_step is None


def test_t4_revision_and_calls(app):
    app.start("Pizza Shop", stop_after=set())
    values, _ = app.current("0")
    assert values["revision_number"] == 3
    assert values["draft"] == "Essay draft citing F1 F3 F5 F6 F4"
    assert values["count"] == 6
    roles = [r for r, _ in app.provider.log]
    assert roles.count("writer") == 2
    assert roles.count("critic") == 1


def test_t5_writer_inputs(app):
    app.start("Pizza Shop", stop_after=set())
    writer_calls = [msgs for role, msgs in app.provider.log if role == "writer"]
    assert len(writer_calls) == 2

    first_system = writer_calls[0][0].content
    first_human = writer_calls[0][1].content
    assert "800-word blog post" in first_system
    assert first_system.rstrip().endswith(
        "\n\n".join(
            [
                "[F1] A wood-fired oven reaches a temperature of 450 degrees Celsius and bakes a pizza in ninety seconds.",
                "[F3] The first pizza shop in Velmora opened in 1897 and sold slices.",
                "[F5] Delivery in Velmora began in 1921 with bicycles carrying insulated boxes.",
            ]
        )
    )
    assert first_human == "Pizza Shop\n\nHere is my plan:\n\nPlan for Pizza Shop: I. Origins II. Ovens III. Delivery"

    second_system = writer_calls[1][0].content
    for tag in ("F1", "F3", "F5", "F6", "F4"):
        assert f"[{tag}]" in second_system

    for sysmsg, human in writer_calls:
        assert "Critique" not in sysmsg.content
        assert "Essay draft citing" not in sysmsg.content


def test_t6_research_content_and_queries(app):
    app.start("Pizza Shop", stop_after={"research_plan"})
    values, _ = app.current("0")
    tags_after_plan = [t.split("]")[0].lstrip("[") for t in values["content"]]
    assert tags_after_plan == ["F1", "F3", "F5"]

    app.continue_run("0", stop_after=set())
    values, _ = app.current("0")
    tags_final = [t.split("]")[0].lstrip("[") for t in values["content"]]
    assert tags_final == ["F1", "F3", "F5", "F6", "F4"]
    assert values["queries"] == ["oven temperature", "first shop opened", "delivery began"]

    researcher_plan_calls = [m for r, m in app.provider.log if r == "researcher_plan"]
    first_turn_messages = researcher_plan_calls[0]
    joined = " ".join(m.content for m in first_turn_messages if hasattr(m, "content"))
    assert "Pizza Shop" in joined
    assert "Plan for Pizza Shop" in joined

    researcher_critique_calls = [m for r, m in app.provider.log if r == "researcher_critique"]
    first_critique_turn = researcher_critique_calls[0]
    human_msgs = [m.content for m in first_critique_turn if m.type == "human"]
    assert human_msgs == ["Critique: say more about how delivery changed and how early shops worked."]


def test_t9_max_revisions_one(app):
    app.start("Pizza Shop", stop_after=set(), max_revisions=1)
    values, next_step = app.current("0")
    hist = app.history("0")
    order = _last_steps(hist)
    assert order == ["planner", "research_plan", "generate"]
    assert values["revision_number"] == 2
    roles = [r for r, _ in app.provider.log]
    assert "critic" not in roles
    assert next_step is None


def test_t11_second_thread_isolated(app):
    app.start("Pizza Shop", stop_after=set())
    app.start("New England IPA", stop_after=set(), max_revisions=1)
    assert app.threads() == ["0", "1"]

    values1, _ = app.current("1")
    tags = [t.split("]")[0].lstrip("[") for t in values1["content"]]
    assert tags == ["F8"]
    assert values1["plan"] == "Plan for New England IPA: I. Origins II. Ovens III. Delivery"
    assert values1["draft"] == "Essay draft citing F8"
    for tag in ["F1", "F2", "F3", "F4", "F5", "F6", "F7"]:
        assert tag not in values1["plan"]
        assert tag not in values1["draft"]
        assert not any(tag in c for c in values1["content"])
    assert len(app.history("1")) == 3

    values0, _ = app.current("0")
    assert values0["draft"] == "Essay draft citing F1 F3 F5 F6 F4"


def test_t12_stop_after(app):
    app.start("Pizza Shop")  # default stop_after: all five steps
    values, next_step = app.current("0")
    assert values["last_step"] == "planner"
    assert values["count"] == 1
    assert next_step == "research_plan"

    app.continue_run("0")
    values, _ = app.current("0")
    assert values["last_step"] == "research_plan"
    assert values["count"] == 2


def test_t12b_stop_after_generate(app):
    app.start("Pizza Shop", stop_after={"generate"})
    values, next_step = app.current("0")
    assert values["last_step"] == "generate"
    assert values["count"] == 3


def test_t16_step_limit_per_thread(app):
    app.start("Pizza Shop", stop_after=set(), max_revisions=10)
    values, next_step = app.current("0")
    assert values["last_step"] == "reflect"
    assert values["count"] == 10
    assert next_step == "research_critique"
    tags = [t.split("]")[0].lstrip("[") for t in values["content"]]
    assert tags == ["F1", "F3", "F5", "F6", "F4", "F6", "F4"]

    before = dict(values)
    app.continue_run("0", stop_after=set())
    after, _ = app.current("0")
    assert after == before
