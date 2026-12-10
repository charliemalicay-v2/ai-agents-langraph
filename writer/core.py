"""WriterApp: the shared operations (spec 5.3) on top of the compiled graph."""

import threading
from typing import Iterator, Optional

from langchain_core.messages import AIMessageChunk
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from .graph import build_graph
from .record import STEPS, initial_record
from .search_types import SearchBackend
from .settings import MAX_REVISIONS_DEFAULT, SNAPSHOT_CUT_CONTENT, SNAPSHOT_CUT_TEXT, STEP_LIMIT_PER_THREAD

_AS_NODE = {"plan": "planner", "draft": "generate", "critique": "reflect"}


def _cut(text: str, n: int) -> str:
    return text[:n] + "..."


class RunEvent:
    def __init__(self, kind: str, data):
        self.kind = kind
        self.data = data

    def __repr__(self):
        return f"RunEvent({self.kind!r}, {self.data!r})"


class WriterApp:
    def __init__(self, provider, search: SearchBackend, approver=None):
        self.provider = provider
        self.search = search
        self.approver = approver
        self._checkpointer = InMemorySaver()
        self._graph = build_graph(provider, search).compile(checkpointer=self._checkpointer)
        self._threads: list[str] = []
        self._iterations: dict[str, int] = {}
        self._pending_stop_after: dict[str, set] = {}
        self._lock = threading.Lock()

    # -- helpers -----------------------------------------------------

    def _cfg(self, thread: str) -> dict:
        return {"configurable": {"thread_id": thread}}

    def threads(self) -> list[str]:
        return list(self._threads)

    def current(self, thread: str):
        state = self._graph.get_state(self._cfg(thread))
        next_step = state.next[0] if state.next else None
        return dict(state.values), next_step

    def pending_approval(self, thread: str) -> Optional[dict]:
        state = self._graph.get_state(self._cfg(thread))
        if state.interrupts:
            return state.interrupts[0].value
        return None

    def _history_snapshots(self, thread: str):
        snaps = []
        for snap in self._graph.get_state_history(self._cfg(thread)):
            ns = snap.config["configurable"].get("checkpoint_ns", "")
            if ns:
                continue  # skip subgraph-namespaced checkpoints
            if not snap.values.get("last_step"):
                continue
            snaps.append(snap)
        return snaps

    def history(self, thread: str) -> list[str]:
        lines = []
        for snap in self._history_snapshots(thread):
            cp_id = snap.config["configurable"]["checkpoint_id"]
            next_step = snap.next[0] if snap.next else ""
            v = snap.values
            lines.append(
                f"{thread}:{v['count']}:{v['last_step']}:{next_step}:{v['revision_number']}:{cp_id}"
            )
        return lines

    def snapshots(self, thread: str) -> str:
        out_lines = []
        for snap in self._history_snapshots(thread):
            cp_id = snap.config["configurable"]["checkpoint_id"]
            next_step = snap.next[0] if snap.next else ""
            v = snap.values
            out_lines.append(f"{thread}:{v['count']}:{v['last_step']}:{next_step}:{v['revision_number']}:{cp_id}")
            out_lines.append(f"  plan:      {_cut(v.get('plan', ''), SNAPSHOT_CUT_TEXT)}")
            out_lines.append(f"  draft:     {_cut(v.get('draft', ''), SNAPSHOT_CUT_TEXT)}")
            out_lines.append(f"  critique:  {_cut(v.get('critique', ''), SNAPSHOT_CUT_TEXT)}")
            for item in v.get("content", []):
                out_lines.append(f"  content:   {_cut(item, SNAPSHOT_CUT_CONTENT)}")
            out_lines.append("")
        return "\n".join(out_lines)

    def modify(self, thread: str, field: str, new_text: str) -> None:
        if field not in _AS_NODE:
            raise ValueError(f"unknown field: {field}")
        values, _ = self.current(thread)
        values[field] = new_text
        values["last_step"] = _AS_NODE[field]
        self._graph.update_state(self._cfg(thread), values, as_node=_AS_NODE[field])
        self._pending_stop_after.pop(thread, None)

    def rewind(self, thread: str, snapshot_id: str) -> None:
        target = None
        for snap in self._history_snapshots(thread):
            if snap.config["configurable"]["checkpoint_id"] == snapshot_id:
                target = snap
                break
        if target is None:
            raise ValueError(f"no such snapshot: {snapshot_id}")
        self._graph.update_state(self._cfg(thread), dict(target.values), as_node=target.values["last_step"])
        self._pending_stop_after.pop(thread, None)

    # -- running -------------------------------------------------------

    def start_stream(self, topic: str, stop_after=None, max_revisions: int = MAX_REVISIONS_DEFAULT) -> Iterator[RunEvent]:
        err = self.provider.check()
        if err:
            yield RunEvent("info", err)
            return
        thread = str(len(self._threads))
        self._threads.append(thread)
        self._iterations[thread] = 0
        first_input = initial_record(topic, max_revisions)
        yield from self._drive(thread, first_input, stop_after)

    def start(self, topic: str, stop_after=None, max_revisions: int = MAX_REVISIONS_DEFAULT) -> str:
        lines = []
        for ev in self.start_stream(topic, stop_after, max_revisions):
            lines.append(f"[{ev.kind}] {ev.data}")
        return "\n".join(lines)

    def continue_stream(self, thread: str, stop_after=None) -> Iterator[RunEvent]:
        if thread in self._pending_stop_after:
            yield RunEvent("info", "waiting for query approval")
            return
        yield from self._drive(thread, None, stop_after)

    def continue_run(self, thread: str, stop_after=None) -> str:
        lines = []
        for ev in self.continue_stream(thread, stop_after):
            lines.append(f"[{ev.kind}] {ev.data}")
        return "\n".join(lines)

    def approve_stream(self, thread: str, decisions: list) -> Iterator[RunEvent]:
        stop_after = self._pending_stop_after.pop(thread, set(STEPS))
        yield from self._drive(thread, Command(resume=decisions), stop_after)

    def approve(self, thread: str, decisions: list) -> str:
        lines = []
        for ev in self.approve_stream(thread, decisions):
            lines.append(f"[{ev.kind}] {ev.data}")
        return "\n".join(lines)

    def _drive(self, thread: str, first_input, stop_after) -> Iterator[RunEvent]:
        if stop_after is None:
            stop_after = set(STEPS)
        cfg = self._cfg(thread)

        if first_input is None:
            state = self._graph.get_state(cfg)
            if not state.next:
                yield RunEvent("info", "run has ended")
                return

        inp = first_input
        with self._lock:
            while self._iterations.get(thread, 0) < STEP_LIMIT_PER_THREAD:
                for ns, mode, data in self._graph.stream(
                    inp, cfg, stream_mode=["updates", "messages", "custom"],
                    subgraphs=True, interrupt_after=list(STEPS),
                ):
                    if mode == "messages":
                        chunk, metadata = data
                        if ns == () and metadata.get("langgraph_node") in ("planner", "generate", "reflect"):
                            if isinstance(chunk, AIMessageChunk) and chunk.content:
                                yield RunEvent("token", chunk.content)
                    elif mode == "updates":
                        if ns == ():
                            for node_name, update in data.items():
                                if node_name in STEPS:
                                    self._iterations[thread] = self._iterations.get(thread, 0) + 1
                                    yield RunEvent(
                                        "step",
                                        f"{node_name} (count={update.get('count')}, rev={update.get('revision_number')})",
                                    )
                    elif mode == "custom":
                        if isinstance(data, dict) and "notice" in data:
                            yield RunEvent("notice", data["notice"])

                inp = None

                state = self._graph.get_state(cfg)
                if state.interrupts:
                    payload = state.interrupts[0].value
                    if self.approver is not None:
                        inp = Command(resume=self.approver(payload))
                        continue
                    self._pending_stop_after[thread] = stop_after
                    yield RunEvent("approval", payload)
                    return

                if not state.next:
                    return
                if state.values.get("last_step") in stop_after:
                    return
