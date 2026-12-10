"""R17: local folder search, a labelled offline stand-in for live DuckDuckGo search (spec 7)."""

import re
from pathlib import Path

from .search_types import SearchOutcome

STOPWORDS = frozenset(
    "the and for are was were with from that this how what why its into than has had but not".split()
)

_WORD_RE = re.compile(r"[a-z0-9]+")


def _words(text: str) -> set[str]:
    return {
        w
        for w in _WORD_RE.findall(text.lower())
        if len(w) >= 3 and w not in STOPWORDS
    }


class LibrarySearch:
    """Stand-in for live DuckDuckGo search (spec 7, R17): matches a query against
    `.txt`/`.md` files in a local folder by shared words."""

    def __init__(self, library_dir: Path):
        self.library_dir = Path(library_dir)

    def _passages(self):
        for path in sorted(self.library_dir.iterdir()):
            if path.suffix not in (".txt", ".md"):
                continue
            text = path.read_text(encoding="utf-8")
            parts = re.split(r"\n\s*\n", text)
            for idx, part in enumerate(parts):
                part = part.strip()
                if part:
                    yield path.name, idx, part

    def search(self, query: str) -> SearchOutcome:
        query_words = _words(query)
        scored = []
        for filename, idx, passage in self._passages():
            score = len(query_words & _words(passage))
            if score >= 1:
                scored.append((-score, filename, idx, passage))
        scored.sort(key=lambda t: (t[0], t[1], t[2]))
        texts = [passage for *_rest, passage in scored[:2]]
        return SearchOutcome(texts=texts, notices=[])
