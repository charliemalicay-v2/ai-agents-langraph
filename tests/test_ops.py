"""T10, T13-T15, T20 (R10, R13-R15)."""

import pytest


def _last_steps(history_lines):
    return [line.split(":")[2] for line in history_lines]


def _counts(history_lines):
    return [int(line.split(":")[1]) for line in history_lines]


def test_t10_history(app):
    app.start("Pizza Shop", stop_after=set())
    hist = app.history("0")
    assert len(hist) == 6
    assert _counts(hist) == [6, 5, 4, 3, 2, 1]
    assert _last_steps(hist) == [
        "generate",
        "research_critique",
        "reflect",
        "generate",
        "research_plan",
        "planner",
    ]
    ids = [line.split(":")[5] for line in hist]
    assert len(set(ids)) == len(ids)

    count3_line = [line for line in hist if line.split(":")[1] == "3"][0]
    assert count3_line.split(":")[2] == "generate"
    # the count-3 snapshot's own draft is the first draft, not the (also-matching) final one
    count3_snap = next(s for s in app._history_snapshots("0") if s.values["count"] == 3)
    assert count3_snap.values["draft"] == "Essay draft citing F1 F3 F5"


def test_t13_viewing(app):
    app.start("Pizza Shop", stop_after={"planner"})
    values, next_step = app.current("0")
    assert values["plan"] == "Plan for Pizza Shop: I. Origins II. Ovens III. Delivery"
    assert next_step == "research_plan"

    hist = app.history("0")
    assert len(hist) == 1
    parts = hist[0].split(":")
    assert parts[0] == "0"
    assert parts[1] == "1"
    assert parts[2] == "planner"
    assert parts[3] == "research_plan"
    assert parts[4] == "1"

    snaps_text = app.snapshots("0")
    expected_cut = values["plan"][:80] + "..."
    assert expected_cut in snaps_text

    # calling twice changes nothing
    values2, next2 = app.current("0")
    assert values2 == values
    assert next2 == next_step
    hist2 = app.history("0")
    assert hist2 == hist


def test_t14_modify(app):
    app.start("Pizza Shop", stop_after={"planner"})
    new_plan = "Discuss the importance of jelly donuts in pizza making"
    app.modify("0", "plan", new_plan)

    values, next_step = app.current("0")
    assert values["plan"] == new_plan
    assert values["last_step"] == "planner"
    assert values["count"] == 2
    assert next_step == "research_plan"

    hist = app.history("0")
    count1_line = [line for line in hist if line.split(":")[1] == "1"][0]
    assert count1_line.split(":")[2] == "planner"
    snaps_text = app.snapshots("0")
    assert "Plan for Pizza Shop: I. Origins II. Ovens III. Delivery"[:80] + "..." in snaps_text

    app.continue_run("0")
    app.continue_run("0")

    writer_calls = [msgs for role, msgs in app.provider.log if role == "writer"]
    assert any(new_plan in m.content for m in writer_calls[0] if hasattr(m, "content"))

    values, _ = app.current("0")
    assert values["count"] == 4
    assert values["revision_number"] == 2


def test_t15_rewind(app):
    app.start("Pizza Shop", stop_after={"planner"})
    new_plan = "Discuss the importance of jelly donuts in pizza making"
    app.modify("0", "plan", new_plan)
    app.continue_run("0")
    app.continue_run("0")

    hist_before = app.history("0")
    count1_entry = [line for line in hist_before if line.split(":")[1] == "1"][0]
    snapshot_id = count1_entry.split(":")[5]

    app.rewind("0", snapshot_id)
    values, next_step = app.current("0")
    assert values["plan"] == "Plan for Pizza Shop: I. Origins II. Ovens III. Delivery"
    assert values["content"] == []
    assert values["draft"] == ""
    assert values["revision_number"] == 1
    assert values["last_step"] == "planner"
    assert values["count"] == 5
    assert next_step == "research_plan"

    hist_after_rewind = app.history("0")
    assert len(hist_after_rewind) == 5
    for old_line, new_line in zip(hist_before, hist_after_rewind[1:]):
        assert old_line == new_line

    app.continue_run("0")
    app.continue_run("0")

    writer_calls = [msgs for role, msgs in app.provider.log if role == "writer"]
    last_human = [m.content for m in writer_calls[-1] if m.type == "human"][0]
    assert "jelly" not in last_human
    assert "Plan for Pizza Shop" in last_human

    values, _ = app.current("0")
    assert values["draft"] == "Essay draft citing F1 F3 F5"
    assert values["count"] == 7


def test_modify_sets_last_step_to_attributed_node_even_out_of_order(manual_app):
    """Regression: modify() must write last_step as the node attributed to the
    field (R14 'as if written by'), not whatever last_step happened to be
    before the modify — these differ whenever you've moved past that step."""
    manual_app.start("Pizza Shop")  # stops after planner
    manual_app.continue_run("0")  # runs research_plan, pauses for query approval
    payload = manual_app.pending_approval("0")
    manual_app.approve("0", list(payload["queries"]))  # research_plan now completed

    manual_app.modify("0", "plan", "A new plan about jelly donuts")
    values, next_step = manual_app.current("0")
    assert values["last_step"] == "planner"
    assert next_step == "research_plan"


def test_t20_snapshot_cuts(app):
    app.start("Pizza Shop", stop_after=set())
    text = app.snapshots("0")
    assert "[F1] A wood-fired ov..." in text
    final_draft = "Essay draft citing F1 F3 F5 F6 F4"
    assert (final_draft[:80] + "...") in text
