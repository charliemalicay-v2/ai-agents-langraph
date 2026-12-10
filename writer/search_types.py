"""The search contract shared by every search backend (spec 5.4)."""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class SearchOutcome:
    texts: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)


class SearchBackend(Protocol):
    def search(self, query: str) -> SearchOutcome: ...
