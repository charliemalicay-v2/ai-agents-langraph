"""T18 (R12, R13) plus the query-approval panel."""

from writer.record import STEPS
from writer.settings import DEFAULT_TOPIC
from writer.ui import build_ui


def test_t18_browser_page_elements(app):
    demo, handles = build_ui(app)

    tab_labels = set()

    def _walk(block):
        if type(block).__name__ == "Tab" and getattr(block, "label", None):
            tab_labels.add(block.label)
        for child in getattr(block, "children", None) or []:
            _walk(child)

    _walk(demo)
    assert {"Agent", "Plan", "Research Content", "Draft", "Critique", "StateSnapShots"} <= tab_labels

    assert handles["topic_box"].value == DEFAULT_TOPIC
    choice_values = {c[1] if isinstance(c, tuple) else c for c in handles["stop_after_box"].choices}
    assert choice_values == set(STEPS)
    assert list(handles["stop_after_box"].value) == list(STEPS)

    for name in ("plan_refresh", "plan_modify", "draft_refresh", "draft_modify", "critique_refresh", "critique_modify"):
        assert handles[name] is not None
    assert handles["research_refresh"] is not None

    assert handles["approval_group"].visible is False
    assert handles["approval_table"].datatype == ["bool", "str"]
    assert handles["approve_btn"] is not None

    assert handles["live_output"].lines == 5
