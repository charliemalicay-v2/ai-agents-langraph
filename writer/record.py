"""The run record (RunRecord) and the five binding step names (spec 5.1, 5.2)."""

import operator
from typing import Annotated, TypedDict

STEPS = ("planner", "research_plan", "generate", "reflect", "research_critique")


class RunRecord(TypedDict):
    task: str
    plan: str
    draft: str
    critique: str
    content: list[str]
    queries: list[str]
    revision_number: int
    max_revisions: int
    last_step: str
    count: Annotated[int, operator.add]


def initial_record(task: str, max_revisions: int = 2) -> RunRecord:
    return RunRecord(
        task=task,
        plan="",
        draft="",
        critique="",
        content=[],
        queries=[],
        revision_number=1,
        max_revisions=max_revisions,
        last_step="",
        count=0,
    )
