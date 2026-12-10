"""T17 (R18), T19 (R4, R5, R8, R20)."""

from writer.core import WriterApp
from writer.models import OllamaProvider
from writer.prompts import CRITIC_PROMPT, PLAN_PROMPT, RESEARCH_CRITIQUE_PROMPT, RESEARCH_PLAN_PROMPT, WRITER_PROMPT
from writer.settings import BLOG_FORM, NUM_CTX, TEMPERATURE


def test_t17_ollama_unreachable(library_search):
    provider = OllamaProvider(base_url="http://127.0.0.1:1")
    app = WriterApp(provider, library_search)
    out = app.start("Pizza Shop")
    assert "Ollama is not reachable" in out
    assert app.threads() == []


def test_t17_model_missing(monkeypatch, library_search):
    class FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"models": [{"name": "some-other-model:latest"}]}

    import requests

    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeResp())

    provider = OllamaProvider()
    app = WriterApp(provider, library_search)
    out = app.start("Pizza Shop")
    assert "is not available" in out
    assert "llama3.1:8b" in out
    assert app.threads() == []


def test_t19_prompts_and_settings():
    assert BLOG_FORM in PLAN_PROMPT
    assert BLOG_FORM in WRITER_PROMPT
    assert "essay" not in PLAN_PROMPT.lower().replace("blog", "")
    assert "5-paragraph" not in PLAN_PROMPT
    assert "5-paragraph" not in WRITER_PROMPT
    assert "3 queries max" in RESEARCH_PLAN_PROMPT
    assert "2 queries max" in RESEARCH_CRITIQUE_PROMPT
    assert "editor" in CRITIC_PROMPT.lower()
    assert TEMPERATURE == 0
    assert NUM_CTX > 2048


def test_t19_real_model_is_configured_with_temperature_zero_and_tools():
    """Builds the real ChatOllama (no network call) and checks its settings
    and that it accepts the researcher's web_search tool (R20)."""
    from writer.research import web_search

    provider = OllamaProvider()
    model = provider.model("writer")
    assert model.temperature == 0
    assert model.num_ctx == NUM_CTX
    bound = model.bind_tools([web_search])
    assert bound is not None
