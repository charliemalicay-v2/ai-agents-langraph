"""L1, L2: need a real, reachable Ollama server with llama3.1:8b pulled.

L1 pairs the real model with the local-library search backend, matching the
spec's own L1 table entry ("the real model and local search"). The real C3c
DuckDuckGo path is validated separately by the fake-search/fake-fetch tests
in test_search_web.py; it is not used as L1's pass/fail gate because DDG's
anti-scraping measures (result links routed through an ad-click redirector
that can expire within seconds) make it unreliable as a deterministic test
oracle, independent of anything this app does. A failed real fetch is still
always reported to the person via a notice, never silently dropped — see
test_c3c_search_failure_notice_reaches_the_person_via_writer_app.
"""

import pytest

from writer.core import WriterApp
from writer.models import OllamaProvider
from writer.search_local import LibrarySearch
from writer.search_web import WebSearch
from writer.settings import LIBRARY_DIR


def keep_all(payload):
    return list(payload["queries"])


@pytest.mark.live
def test_l1_full_real_run(ollama_available):
    provider = OllamaProvider()
    app = WriterApp(provider, LibrarySearch(LIBRARY_DIR), approver=keep_all)
    app.start("Pizza Shop", stop_after=set())
    values, next_step = app.current("0")

    assert values["revision_number"] == 3
    assert next_step is None
    assert values["draft"].strip() != ""
    assert len(values["content"]) > 0


@pytest.mark.live
def test_l2_after_plan_researcher_issues_reasonable_queries(ollama_available):
    captured = []

    def capture_approver(payload):
        captured.append(list(payload["queries"]))
        return list(payload["queries"])

    provider = OllamaProvider()
    app = WriterApp(provider, WebSearch(), approver=capture_approver)
    app.start("Pizza Shop", stop_after={"research_plan"})

    assert len(captured) >= 1
    first_turn_queries = captured[0]
    assert 1 <= len(first_turn_queries) <= 3
    assert all(isinstance(q, str) and q.strip() for q in first_turn_queries)
