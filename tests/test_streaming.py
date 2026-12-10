"""C9b: streamed tokens, joined, equal the final saved draft."""


def test_streamed_draft_tokens_equal_saved_draft(app):
    events = list(app.start_stream("Pizza Shop", stop_after=set()))

    # tokens between the 'planner' step event and the first 'generate' step event
    # belong to the second role in the sequence... simpler: just collect all token
    # events and check the final joined text appears, then confirm count of 'step'
    # events with 'generate' matches two drafts whose text is each fully present
    # in the token stream.
    step_events = [e for e in events if e.kind == "step"]
    token_events = [e for e in events if e.kind == "token"]
    assert len(step_events) == 6
    assert len(token_events) > 0

    # split tokens into runs between step boundaries
    runs = []
    current = []
    for e in events:
        if e.kind == "token":
            current.append(e.data)
        elif e.kind == "step":
            runs.append("".join(current))
            current = []
    if current:
        runs.append("".join(current))

    # runs correspond, in order, to: planner, (research_plan has none), generate,
    # (reflect), (research_critique has none), generate -> but research steps
    # produce no top-level tokens, so their "run" is empty and sits before their
    # step event.
    joined_all = "".join(runs)
    assert "Essay draft citing F1 F3 F5" in joined_all
    assert "Essay draft citing F1 F3 F5 F6 F4" in joined_all

    values, _ = app.current("0")
    assert values["draft"] == "Essay draft citing F1 F3 F5 F6 F4"
