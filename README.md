# ai-agents-langraph

A plan → research → draft → critique **writer agent**, built with LangGraph, that produces an ~800-word blog post through a bounded revision loop — with every step saved per-thread so a person can stop, inspect, edit, rewind, and resume at any point.

## What this app does

Given a topic (e.g. "Pizza Shop"), the app runs five roles through a graph:

```
planner → research_plan → generate → reflect → research_critique → generate → ... → done
```

- **Planner** writes a structured outline for an 800-word blog post (intro + 3 body sections + conclusion).
- **Researcher** (`research_plan` / `research_critique`) is an *agentic* researcher: it decides its own search queries, can search again after reading results, and stops on its own (capped at 5 turns). Before any search runs, **you approve, edit, or drop each proposed query** in the UI.
- **Writer** (`generate`) drafts the post using the topic, plan, and all research gathered so far.
- **Critic** (`reflect`) reviews the draft like an editor and writes feedback.
- The loop repeats (more research → another draft) until `revision_number` exceeds `max_revisions` (default 2 drafts).

Every step is a saved, inspectable checkpoint. You can:
- **Stop after any chosen step** (checkboxes in the UI) and resume later.
- **Modify** the plan, draft, or critique by hand and continue from there.
- **Rewind** to any earlier step and continue the run from that point.
- **Stream** the model's words as they're written, live, in the UI.
- See the **state snapshot / history** of a thread at any point.

Research can come from either **real, live DuckDuckGo search** (fetches and parses result pages itself) or an **offline local-folder stand-in** (`library/`, for demos/tests without network access).

See [`spec.md`](spec.md) for the full specification this app was built against, and [`resolved-decisions.md`](resolved-decisions.md) for every design decision made and why.

## Tech stack

| Layer | Technology |
|---|---|
| Agent orchestration | [LangGraph](https://github.com/langchain-ai/langgraph) (`StateGraph`, `InMemorySaver` checkpointer, `interrupt()`, subgraphs) |
| LLM integration | [LangChain](https://github.com/langchain-ai/langchain) (`init_chat_model`) + [`langchain-ollama`](https://github.com/langchain-ai/langchain) (`ChatOllama`) |
| LLM runtime | [Ollama](https://ollama.com) (local, no cloud API key) |
| Web search | [`ddgs`](https://github.com/deedy5/ddgs) (keyless DuckDuckGo search) |
| Page fetching/parsing | `requests` + `BeautifulSoup4` |
| UI | [Gradio](https://gradio.app) (Blocks, tabs, streaming generators) |
| Package/env management | [`uv`](https://github.com/astral-sh/uv) |
| Testing | `pytest` (offline suite + a `live` marker for tests needing a real Ollama server) |
| Language | Python ≥ 3.11 |

## Models

All models run **locally via Ollama** — no cloud API key needed.

| Role | Model | Why |
|---|---|---|
| Planner, Writer, Critic | **`llama3.1:8b`** | Good enough quality/speed for plain-text generation tasks. |
| Researcher (`research_plan`, `research_critique`) | **`qwen2.5:14b`** | `llama3.1:8b` was found (via live testing) to unreliably drop into plain-text tool-call formatting once given a real, full-length plan — silently producing zero search queries. `qwen2.5:14b` calls the `web_search` tool reliably instead. See `resolved-decisions.md` for the full writeup. |

Both models run at `temperature=0` with an 8192-token context window.

## Setup

### 1. Install [Ollama](https://ollama.com) and pull the models

```bash
# Install Ollama (see https://ollama.com/download for your OS)
ollama serve                 # start the Ollama server (default: http://localhost:11434)
ollama pull llama3.1:8b      # ~4.9 GB
ollama pull qwen2.5:14b      # ~9.0 GB
```

If Ollama is running on a non-default host/port, set `OLLAMA_HOST` (e.g. `export OLLAMA_HOST=http://127.0.0.1:11535`) before running the app or tests.

### 2. Install Python dependencies

Using [`uv`](https://github.com/astral-sh/uv) (recommended):

```bash
uv sync --extra dev
```

Or with plain `pip` in a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Running the app

Launch the Gradio browser UI:

```bash
uv run python app.py
```

This uses **live DuckDuckGo search** by default. To use the offline local-folder search instead (no network needed, deterministic results — handy for a demo):

```bash
uv run python app.py --library
```

Then open the printed URL (default `http://127.0.0.1:7860`) in your browser:

1. Enter a topic (default: "Pizza Shop") and click **Generate Essay**.
2. When a query-approval panel appears, review the proposed search queries — keep, edit, or drop each one — then click **Approve queries**.
3. Watch the draft stream live in the **Live Agent Output** box, or check the **Plan / Draft / Critique / Research Content** tabs.
4. Use the **Interrupt After State** checkboxes to pause after specific steps, the **Thread** / **Step (history)** dropdowns + **Rewind to step** to go back, and **Modify** on any tab to hand-edit a step's output.

## Running the tests

```bash
# Offline suite — no Ollama/network needed, uses scripted stand-in models
uv run pytest -m "not live"

# Live suite — needs a real, reachable Ollama server with both models pulled
uv run pytest -m live
```

## Project layout

```
app.py                  # entry point (Gradio UI launcher)
writer/
  settings.py            # all tunable constants (models, limits, paths)
  record.py              # RunRecord (per-thread state) schema
  prompts.py             # planner/writer/critic/researcher prompts
  models.py              # OllamaProvider (per-role model selection)
  search_local.py        # offline library/ folder search (stand-in)
  search_web.py          # real DuckDuckGo search + page fetching
  research.py            # agentic research subgraph (search + approval pause)
  graph.py               # the parent LangGraph StateGraph
  core.py                # WriterApp — drives the graph, thread/history/rewind ops
  ui.py                  # Gradio Blocks UI
library/                 # sample offline-search documents
tests/                   # pytest suite (offline stand-ins + live tests)
spec.md                  # the original specification
resolved-decisions.md    # every design decision made, and why
```
