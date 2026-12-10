"""The browser page (C8a), Gradio. Labels follow the course (spec 10's course-names table)."""

import gradio as gr

from .record import STEPS
from .settings import DEFAULT_TOPIC, LIVE_OUTPUT_LINES


def _tail_lines(text: str) -> str:
    return "\n".join(text.split("\n")[-LIVE_OUTPUT_LINES:])


def _append_event(buf: str, ev) -> str:
    if ev.kind == "token":
        return buf + ev.data
    if ev.kind == "step":
        return buf + f"\n[step] {ev.data}\n"
    if ev.kind == "notice":
        return buf + f"\n[notice] {ev.data}\n"
    if ev.kind == "info":
        return buf + f"\n[info] {ev.data}\n"
    if ev.kind == "approval":
        return buf + "\n[approval] waiting for query approval\n"
    return buf


def _approval_visible_update(app, thread):
    if not thread:
        return gr.update(visible=False), "", []
    payload = app.pending_approval(thread)
    if not payload:
        return gr.update(visible=False), "", []
    status = f"Step: {payload['step']} | Turn: {payload['turn']} — approve, edit or drop each query (C5b pause) before it is searched."
    rows = [[True, q] for q in payload["queries"]]
    return gr.update(visible=True), status, rows


def build_ui(app, research_source_label: str = ""):
    with gr.Blocks(title="Writer") as demo:
        if research_source_label:
            gr.Markdown(f"**Research source:** {research_source_label}")
        with gr.Tab("Agent"):
            topic_box = gr.Textbox(label="Essay Topic", value=DEFAULT_TOPIC)
            with gr.Row():
                generate_btn = gr.Button("Generate Essay")
                continue_btn = gr.Button("Continue Essay")
            stop_after_box = gr.CheckboxGroup(
                choices=list(STEPS), value=list(STEPS), label="Interrupt After State"
            )
            with gr.Row():
                thread_dd = gr.Dropdown(choices=[], label="Thread", interactive=True)
                step_dd = gr.Dropdown(choices=[], label="Step (history)", interactive=True)
                rewind_btn = gr.Button("Rewind to step")
            with gr.Row():
                last_node_box = gr.Textbox(label="Last Node", interactive=False)
                next_node_box = gr.Textbox(label="Next Node", interactive=False)
                thread_box = gr.Textbox(label="Thread", interactive=False)
                rev_box = gr.Textbox(label="Draft Rev", interactive=False)
                count_box = gr.Textbox(label="Count", interactive=False)

            with gr.Group(visible=False) as approval_group:
                approval_status = gr.Markdown()
                approval_table = gr.Dataframe(
                    headers=["keep", "query"],
                    datatype=["bool", "str"],
                    interactive=True,
                    row_count=0,
                    type="array",
                )
                approve_btn = gr.Button("Approve queries")

            live_output = gr.Textbox(
                label="Live Agent Output", lines=LIVE_OUTPUT_LINES, interactive=False
            )

        with gr.Tab("Plan"):
            plan_box = gr.Textbox(label="Plan", lines=10)
            with gr.Row():
                plan_refresh = gr.Button("Refresh")
                plan_modify = gr.Button("Modify")

        with gr.Tab("Draft"):
            draft_box = gr.Textbox(label="Draft", lines=15)
            with gr.Row():
                draft_refresh = gr.Button("Refresh")
                draft_modify = gr.Button("Modify")

        with gr.Tab("Critique"):
            critique_box = gr.Textbox(label="Critique", lines=10)
            with gr.Row():
                critique_refresh = gr.Button("Refresh")
                critique_modify = gr.Button("Modify")

        with gr.Tab("Research Content"):
            research_box = gr.Textbox(label="Research Content", lines=15, interactive=False)
            research_refresh = gr.Button("Refresh")

        with gr.Tab("StateSnapShots"):
            snapshots_box = gr.Textbox(label="StateSnapShots", lines=20, interactive=False)
            snapshots_refresh = gr.Button("Refresh")

        def _refresh_all(thread):
            values, next_step = app.current(thread) if thread else ({}, None)
            vis, status, rows = _approval_visible_update(app, thread)
            research_text = "\n\n".join(values.get("content", [])) if thread else ""
            return (
                values.get("last_step", "") if thread else "",
                next_step or "",
                thread or "",
                str(values.get("revision_number", "")) if thread else "",
                str(values.get("count", "")) if thread else "",
                values.get("plan", "") if thread else "",
                values.get("draft", "") if thread else "",
                values.get("critique", "") if thread else "",
                research_text,
                app.snapshots(thread) if thread else "",
                vis,
                status,
                rows,
            )

        _all_outputs = [
            last_node_box, next_node_box, thread_box, rev_box, count_box,
            plan_box, draft_box, critique_box, research_box, snapshots_box,
            approval_group, approval_status, approval_table, step_dd,
        ]

        def _refresh_all_with_history(thread):
            base = _refresh_all(thread)
            history_update = gr.update(choices=app.history(thread) if thread else [])
            return base + (history_update,)

        _HOLD = tuple(gr.update() for _ in _all_outputs)

        def generate_handler(topic, stop_after_list):
            stop_after = set(stop_after_list)
            buf = ""
            thread_result = None
            for ev in app.start_stream(topic, stop_after=stop_after):
                buf = _append_event(buf, ev)
                if app.threads():
                    thread_result = app.threads()[-1]
                yield (_tail_lines(buf), gr.update(choices=app.threads(), value=thread_result)) + _HOLD
            # the checkpoint for the last completed step only becomes visible
            # via get_state() once the whole stream call above has exhausted,
            # so the full-state refresh happens once, here, not per event.
            yield (_tail_lines(buf), gr.update(choices=app.threads(), value=thread_result)) + _refresh_all_with_history(
                thread_result
            )

        def continue_handler(thread, stop_after_list):
            if not thread:
                yield ("[info] no thread selected", gr.update()) + _HOLD
                return
            stop_after = set(stop_after_list)
            buf = ""
            for ev in app.continue_stream(thread, stop_after=stop_after):
                buf = _append_event(buf, ev)
                yield (_tail_lines(buf), gr.update()) + _HOLD
            yield (_tail_lines(buf), gr.update()) + _refresh_all_with_history(thread)

        def approve_handler(thread, table_rows):
            decisions = []
            for row in table_rows or []:
                keep, query = row[0], row[1]
                keep = keep in (True, "true", "True", 1, "1")
                decisions.append(query if keep else None)
            buf = ""
            for ev in app.approve_stream(thread, decisions):
                buf = _append_event(buf, ev)
                yield (_tail_lines(buf), gr.update()) + _HOLD
            yield (_tail_lines(buf), gr.update()) + _refresh_all_with_history(thread)

        generate_btn.click(
            generate_handler,
            inputs=[topic_box, stop_after_box],
            outputs=[live_output, thread_dd] + _all_outputs,
        )
        continue_btn.click(
            continue_handler,
            inputs=[thread_dd, stop_after_box],
            outputs=[live_output, thread_dd] + _all_outputs,
        )
        approve_btn.click(
            approve_handler,
            inputs=[thread_dd, approval_table],
            outputs=[live_output, thread_dd] + _all_outputs,
        )

        def modify_handler(thread, field, text):
            if thread:
                app.modify(thread, field, text)
            return _refresh_all_with_history(thread)

        plan_modify.click(lambda t, v: modify_handler(t, "plan", v), inputs=[thread_dd, plan_box], outputs=_all_outputs)
        draft_modify.click(lambda t, v: modify_handler(t, "draft", v), inputs=[thread_dd, draft_box], outputs=_all_outputs)
        critique_modify.click(
            lambda t, v: modify_handler(t, "critique", v), inputs=[thread_dd, critique_box], outputs=_all_outputs
        )

        def refresh_handler(thread):
            return _refresh_all_with_history(thread)

        plan_refresh.click(refresh_handler, inputs=[thread_dd], outputs=_all_outputs)
        draft_refresh.click(refresh_handler, inputs=[thread_dd], outputs=_all_outputs)
        critique_refresh.click(refresh_handler, inputs=[thread_dd], outputs=_all_outputs)
        research_refresh.click(refresh_handler, inputs=[thread_dd], outputs=_all_outputs)
        snapshots_refresh.click(refresh_handler, inputs=[thread_dd], outputs=_all_outputs)

        def rewind_handler(thread, step_line):
            if thread and step_line:
                snapshot_id = step_line.split(":")[5]
                app.rewind(thread, snapshot_id)
            return _refresh_all_with_history(thread)

        thread_dd.change(refresh_handler, inputs=[thread_dd], outputs=_all_outputs)
        rewind_btn.click(rewind_handler, inputs=[thread_dd, step_dd], outputs=_all_outputs)

    handles = {
        "topic_box": topic_box,
        "generate_btn": generate_btn,
        "continue_btn": continue_btn,
        "stop_after_box": stop_after_box,
        "thread_dd": thread_dd,
        "step_dd": step_dd,
        "rewind_btn": rewind_btn,
        "last_node_box": last_node_box,
        "next_node_box": next_node_box,
        "thread_box": thread_box,
        "rev_box": rev_box,
        "count_box": count_box,
        "live_output": live_output,
        "approval_group": approval_group,
        "approval_status": approval_status,
        "approval_table": approval_table,
        "approve_btn": approve_btn,
        "plan_box": plan_box,
        "plan_refresh": plan_refresh,
        "plan_modify": plan_modify,
        "draft_box": draft_box,
        "draft_refresh": draft_refresh,
        "draft_modify": draft_modify,
        "critique_box": critique_box,
        "critique_refresh": critique_refresh,
        "critique_modify": critique_modify,
        "research_box": research_box,
        "research_refresh": research_refresh,
        "snapshots_box": snapshots_box,
        "snapshots_refresh": snapshots_refresh,
    }
    return demo, handles
