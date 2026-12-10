"""Entry point: real Ollama provider + real web search, Gradio browser page.

Pass --library to use the local `library/` folder search instead of live
DuckDuckGo (handy for a demo run with no network / to avoid rate limits);
it is a labelled stand-in (R17), not the default C3c path.
"""

import argparse

from writer.core import WriterApp
from writer.models import OllamaProvider
from writer.search_local import LibrarySearch
from writer.search_web import WebSearch
from writer.settings import LIBRARY_DIR
from writer.ui import build_ui


def keep_all(payload: dict) -> list:
    """Default approver for a programmatic run; the browser page instead pauses
    for a person via the query-approval panel (approver=None)."""
    return list(payload["queries"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", action="store_true", help="use the local library/ folder stand-in instead of live DuckDuckGo")
    args = parser.parse_args()

    provider = OllamaProvider()
    if args.library:
        search = LibrarySearch(LIBRARY_DIR)
        source_label = "local library/ folder (labelled stand-in for live DuckDuckGo search, spec R17) — not live web results"
    else:
        search = WebSearch()
        source_label = "live DuckDuckGo search (C3c)"
    app = WriterApp(provider, search, approver=None)

    demo, _handles = build_ui(app, research_source_label=source_label)
    demo.launch()


if __name__ == "__main__":
    main()
