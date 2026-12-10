"""Scripted stand-in model (stand-in for the real provider; spec 7.1).

Labelled stand-in: never used by the real app, only by the offline tests.
"""

import uuid
from typing import Any, Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

AFTER_PLAN_DEFAULT = ["oven temperature", "first shop opened", "delivery began"]
AFTER_PLAN_IPA = ["hops haze"]
AFTER_CRITIQUE = ["drivers vans", "bread morning"]


def _has_tool_message(messages: list[BaseMessage]) -> bool:
    return any(isinstance(m, ToolMessage) for m in messages)


def _task_text(messages: list[BaseMessage]) -> str:
    for m in messages:
        if m.type == "human":
            return m.content
    return ""


def _system_text(messages: list[BaseMessage]) -> str:
    for m in messages:
        if m.type == "system":
            return m.content
    return ""


class LogSink:
    """A plain mutable container so pydantic keeps the reference instead of copying a list field."""

    def __init__(self):
        self.entries: list = []

    def append(self, item):
        self.entries.append(item)


class ScriptedChatModel(BaseChatModel):
    """Replies by role (spec 7.1 table). Logs every input it receives."""

    model_config = {"arbitrary_types_allowed": True}

    role: str
    sink: LogSink
    researcher_mode: str = "script"  # "script" | "always_search"

    @property
    def log(self):
        return self.sink.entries

    @property
    def _llm_type(self) -> str:
        return "scripted-stand-in"

    def bind_tools(self, tools, **kwargs):
        return self

    def _reply_text(self, messages: list[BaseMessage]) -> str:
        if self.role == "planner":
            task = _task_text(messages)
            return f"Plan for {task}: I. Origins II. Ovens III. Delivery"
        if self.role == "writer":
            system = _system_text(messages)
            import re

            tags = []
            for tag in re.findall(r"F\d+", system):
                if tag not in tags:
                    tags.append(tag)
            return "Essay draft citing " + " ".join(tags)
        if self.role == "critic":
            return "Critique: say more about how delivery changed and how early shops worked."
        raise ValueError(f"ScriptedChatModel has no plain-text reply for role {self.role!r}")

    def _researcher_queries(self, messages: list[BaseMessage]) -> list[str]:
        if self.role == "researcher_plan":
            task = _task_text(messages)
            return AFTER_PLAN_IPA if "IPA" in task else AFTER_PLAN_DEFAULT
        if self.role == "researcher_critique":
            return AFTER_CRITIQUE
        raise ValueError(f"not a researcher role: {self.role!r}")

    def _build_ai_message(self, messages: list[BaseMessage]) -> AIMessage:
        if self.role in ("researcher_plan", "researcher_critique"):
            is_first_turn = not _has_tool_message(messages)
            want_search = is_first_turn or self.researcher_mode == "always_search"
            if want_search:
                queries = self._researcher_queries(messages)
                tool_calls = [
                    {"name": "web_search", "args": {"query": q}, "id": f"call_{uuid.uuid4().hex[:8]}"}
                    for q in queries
                ]
                return AIMessage(content="", tool_calls=tool_calls)
            return AIMessage(content="No further searches needed.")
        return AIMessage(content=self._reply_text(messages))

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: Optional[list[str]] = None,
        run_manager=None,
        **kwargs: Any,
    ) -> ChatResult:
        self.log.append((self.role, list(messages)))
        ai = self._build_ai_message(messages)
        return ChatResult(generations=[ChatGeneration(message=ai)])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: Optional[list[str]] = None,
        run_manager=None,
        **kwargs: Any,
    ):
        import re

        self.log.append((self.role, list(messages)))
        ai = self._build_ai_message(messages)
        if ai.tool_calls:
            yield ChatGenerationChunk(
                message=AIMessageChunk(content=ai.content, tool_call_chunks=[
                    {
                        "name": tc["name"],
                        "args": __import__("json").dumps(tc["args"]),
                        "id": tc["id"],
                        "index": i,
                    }
                    for i, tc in enumerate(ai.tool_calls)
                ])
            )
            return
        for piece in re.findall(r"\S+\s*", ai.content):
            yield ChatGenerationChunk(message=AIMessageChunk(content=piece))


class StandInProvider:
    """Stand-in for the real model provider: hands out one ScriptedChatModel per role."""

    def __init__(self, researcher_mode: str = "script"):
        self._sink = LogSink()
        self.researcher_mode = researcher_mode
        self._models: dict = {}

    @property
    def log(self):
        return self._sink.entries

    def model(self, role: str) -> ScriptedChatModel:
        if role not in self._models:
            self._models[role] = ScriptedChatModel(
                role=role, sink=self._sink, researcher_mode=self.researcher_mode
            )
        return self._models[role]

    def check(self) -> Optional[str]:
        return None
