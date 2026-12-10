# Resolved decisions — plan/research/draft/critique writer

Spec: `spec.md` v2. Build mode: **chosen question by question** (not the recommended build).

## Checklist

| Q | Chosen option | vs. course | What to check (non-recommended only) |
|---|---|---|---|
| C1 | **C1b: another kind of piece — a blog post**, ~800 words, intro + 3 body sections (one per plan point) + conclusion | ≠ course choice (course used: C1a, five-paragraph essay) | Planner, writer and critic instructions name "blog post" / the ~800-word, intro+3-sections+conclusion structure instead of "essay" / "5-paragraph"; a run on a sample topic ends with a draft in that form. |
| C2 | **C2c: local model — Ollama, model `llama3.1:8b`**, via `langchain-ollama` (`init_chat_model("ollama:llama3.1:8b", temperature=0)`) | ≠ course choice (course used: C2a OpenAI `gpt-3.5-turbo`) | With the Ollama server running and `llama3.1:8b` pulled, and no API key set, a full run on the sample topic ends after two drafts with research added to the record. |
| C3 | **C3c: keyless web search (DuckDuckGo via the `ddgs` package)**, program fetches top pages itself (requests + BeautifulSoup) and keeps heading/paragraph text | ≠ course choice (course used: C3b Tavily) | Each query adds up to two pieces of page text (headings and paragraphs, whitespace collapsed); a refused/failed search is reported to the person and adds nothing. |
| C4 | **C4b: a research agent that decides its own searches** (model calls a search tool one or more times, reads results, decides whether to continue, turn limit 5) | ≠ course choice (course used: C4a, a short list written in one go) | The research step's model chooses its own searches, stops when it replies without requesting a search or after 5 turns, and every search result it receives is added to the research gathered so far. |
| C5 | **C5b: stop between the model proposing a search and it running**, person can keep/edit/drop each proposed query | ≠ course choice (course used: C5a, searches run immediately) | The run stops after queries are proposed and before any search runs; only the queries the person kept or edited are searched and added. |
| C6 | **C6a: writer sees topic, plan, and all research only** (no critique/previous draft passed directly) | = course choice | — |
| C7 | **C7a: in-memory saved steps** (LangGraph `InMemorySaver`) | = course choice | — |
| C8 | **C8a: browser page** (Gradio) | = course choice | — |
| C9 | **C9b: also stream the model's words as written**, in addition to each finished step | ≠ course choice (course used: C9a, step results only) | While a draft is being written its words appear as they are produced, and the saved record afterwards holds the same complete draft. |

**Model roles, as actually built (updated after live testing).** Planner, writer and critic run on **Ollama's `llama3.1:8b`**. The two researcher roles (`researcher_plan`, `researcher_critique`) run on **`qwen2.5:14b`** instead — a deliberate, live-testing-driven split (`RESEARCHER_MODEL_ID` in `writer/settings.py`; `OllamaProvider.model(role)` in `writer/models.py` picks the model per role). All via `langchain-ollama`'s `ChatOllama` / `init_chat_model`, temperature 0.

**Why the split was needed.** The spec itself warned smaller local models "follow the list-of-queries format less reliably" (C2c) — this was confirmed empirically during live testing (2026-12-10), not just theoretically: with a short, hand-written plan, `llama3.1:8b` correctly emitted a structured tool call for `web_search`. With the real, full-length generated plan (~2,500 characters), the same model instead wrote the call out as **plain text** in its reply (`web_search(query="...")`, `tool_calls=[]`), so the research step silently found nothing to search — `len(content) == 0` in both L1 and a direct replay of the research subgraph with the real plan text reproduced it deterministically. Swapping only the researcher roles to `qwen2.5:14b` fixed this; L1 and L2 then passed against the real server. `OllamaProvider.check()` now verifies both `MODEL_ID` and `RESEARCHER_MODEL_ID` are pulled, reporting whichever is missing by name.

**Framework note (section 4), as actually built.** Current LangGraph (`langgraph` package, `InMemorySaver` from `langgraph.checkpoint.memory`) provides: per-step persistence automatically via the checkpointer on every superstep; **`stop_after` via `interrupt_after=list(STEPS)` passed at *run time* on every `stream()`/`invoke()` call** (a run-time breakpoint, not `interrupt_before` at compile time — run-time breakpoints do not persist across calls, so every resume must re-pass it); editing a record "as if written by" a step via `graph.update_state(config, values, as_node="<step>")`, **where `modify` must also explicitly set `last_step` to the attributed node** (see "Details settled during the build" below — just copying forward whatever `last_step` happened to be is wrong whenever you've moved past that step); history via `graph.get_state_history(config)`, filtered to the parent namespace (`checkpoint_ns == ""`); **rewinding writes on the *latest* config, not the old checkpoint's config** — forking from the old checkpoint's own config under-counts `count` and breaks the binding test table (T15 requires `count` 5, a linear 5-entry history). Snapshot/checkpoint ids are `checkpoint_id` in current releases (the course's `thread_ts` is gone).

## Design decision needed because of the C4b + C5b combination (not in the spec as written)

The spec offers C4 (agentic search loop) and C5 (approve-before-search) as independent options, each written against C4a's flat query list. Combining them requires a concrete design, confirmed here before coding:

- **No new top-level steps.** `research_plan` and `research_critique` remain the only research steps; the `last_step` enum, `RunRecord` schema (`additionalProperties: false`), and the five binding step names are unchanged. The agentic loop and its pauses live *inside* those two steps, not as new steps.
- **Each research step runs a small, shared subgraph** with its own state (messages / turn count / proposed queries / approved queries). As actually built, this is *not* added to the parent graph via `add_node` ("compiled graph as a node"): the subgraph's `ResearchState` schema shares no keys with the parent `RunRecord` (whose schema is `additionalProperties: false`), so instead the two parent step names (`research_plan`, `research_critique`) are thin wrapper node functions (in `writer/graph.py`) that build the subgraph's input dict and **invoke it directly via `research_graph.invoke(inp)`** from inside their own function body, then translate the subgraph's output back into `RunRecord` fields (`content`, `queries`, `last_step`, `count`). The subgraph's internal flow is `agent → search → agent → …`, capped at 5 agent turns.
- **The pause sits at the start of the `search` node** (renamed `search_node` during the build — a parameter named `search` for the `SearchBackend` instance was being shadowed by a node function of the same name), using `interrupt()` as the first statement of that node (confirmed: `interrupt()` re-executes its *own* node from the top on resume, not the whole graph — so earlier completed agent turns are not re-run and not re-searched). The interrupt payload is read back via `state.interrupts` (a tuple of pending `Interrupt` objects) on the parent `WriterApp` side, not via `state.tasks[i].interrupts` (both work per the spike test, but `state.interrupts` is what's actually used). The proposed queries for that turn are shown; the person keeps, edits, or drops each one; `Command(resume=...)` carries the approved list back in. Turns are numbered starting at **1**, not 0 (the subgraph increments `turns` before pausing).
- **Only approved queries are searched**; results append to `content` exactly as C3c/R6 specify (at most 2 texts per query). Dropping every proposed query for a turn still counts as a turn (counts toward the 5-turn cap) and feeds the agent an empty tool result so it can decide whether to continue or stop.
- **`research_plan` writes the full set of approved queries (across all turns) to `queries`** (R9); `research_critique` does not touch `queries` (unchanged course behaviour).
- **R16's 10-step limit is unaffected**: it counts only the five parent steps (`planner`, `research_plan`, `generate`, `reflect`, `research_critique`), never the subgraph's internal agent/search turns or approval pauses.
- **`stop_after`** (R12) still only recognizes the five parent step names; the approval pause is a separate, always-on interrupt inside the two research steps regardless of `stop_after`.

## Test-table adjustments (recommended tests, adjusted for the chosen options)

- Keep `library/` + R17's local-folder search as a **labelled offline stand-in only**, used by the scripted-model tests in place of live DuckDuckGo, so the F-tag expectations in T4–T16 stay checkable offline. The real C3c path (ddgs + requests/BeautifulSoup) gets its own fake-search/fake-fetch tests (below) and is what L1/L2 and the real app use.
- The stand-in researcher becomes a **tool-caller**: turn 1 issues tool calls for the same query lists the spec's stand-in table already gives; turn 2 replies with no tool call (ending the loop). This keeps T4, T6, T16's expected `content`/counts identical. Tests exercising a full run get an auto-approve helper that resumes every pause with "keep all as proposed."
- T5 and T19: assert on the blog-post wording/length string instead of "5-paragraph"; the critic's instructions are checked as an editor, not a teacher.
- T17: checks "Ollama unreachable, or `llama3.1:8b` not available" (not an API key) is reported, no step runs, no thread is created.
- L1/L2: gated on Ollama actually being reachable with the model pulled, rather than `OPENAI_API_KEY`. L2 becomes "the after-plan researcher agent issues 1–3 non-empty search queries before stopping."
- T18: add the query-approval panel (proposed queries, keep/edit/drop controls) to the listed browser-page elements.
- New tests from each chosen non-recommended option's "what to check" sentence (listed in the table above) are written and run as part of the build, per spec section 9 step 4:
  - **C3c:** fake search + fake fetch — at most 2 texts, headings/paragraphs only, whitespace collapsed; a simulated failed fetch is reported and adds nothing.
  - **C4b:** a stand-in that always wants to search more stops exactly at 5 turns.
  - **C5b:** the fake search tool only ever receives the approved query strings, never the dropped ones.
  - **C9b:** streamed chunks for a draft, joined together, equal the final saved `draft` field exactly.

## Walkthrough of every ≠ line and its reason (recommended-path requirement, included here for completeness)

1. **C1 → blog post, ~800 words:** you asked for a different form; wording and length are yours to set, so weak wording risks weak plans/critiques — flagged as the thing to watch in testing.
2. **C2 → Ollama/llama3.1:8b:** keeps topics and documents fully local, no API key; traded off against weaker structured-output reliability and draft quality versus GPT-class models, which is why the checklist calls out swapping to a larger model if testing shows problems.
3. **C3 → DuckDuckGo/ddgs:** avoids a Tavily account/key; traded off against link-only results and the need to fetch/parse pages yourself, and DuckDuckGo can refuse requests under heavy use (handled by R17-equivalent error reporting, never silently).
4. **C4 → agentic research loop:** lets follow-up searches depend on what earlier ones found; traded off against more model calls (turn limit 5 bounds the cost).
5. **C5 → approve before searching:** lets you vet/edit every query a local small model proposes before anything is sent to DuckDuckGo, given weaker reliability from `llama3.1:8b`; traded off against a pause on every research turn (an always-on interrupt, not just an optional stop-after step).
6. **C9 → stream tokens too:** lets you watch an ~800-word draft form rather than wait; traded off against needing the real model calls in streaming mode (`stream_mode="messages"`), filtered to planner/writer/critic nodes only (not researcher tool-call chunks).

## Library versions (current releases, verified via Context7 before writing code)

- `langgraph` (current): `interrupt()` re-executes only its own node on resume; a compiled `StateGraph` can be added as a node of another (subgraph pattern); `InMemorySaver` from `langgraph.checkpoint.memory`; history via `get_state_history`; edit via `update_state(..., as_node=...)`; token streaming via `stream(stream_mode="messages")`.
- `langchain-ollama` / `langchain.chat_models.init_chat_model("ollama:llama3.1:8b", temperature=0)`: supports `bind_tools` and `with_structured_output`.
- **`duckduckgo_search` is renamed/replaced by `ddgs`** (`pip install ddgs`, `from ddgs import DDGS`); exceptions `DDGSException`/`TimeoutException`/`RatelimitException` from `ddgs.exceptions`.
- `requests` + `beautifulsoup4` for fetching and parsing heading/paragraph text from result pages (per spec C3c, not `ddgs`'s own `extract()`, so passage selection is directly testable with a fake fetch).
- Gradio (current release) for the browser page; pytest with a `live` marker for tests needing the real Ollama model.

**Additional settings discovered necessary during the build** (all in `writer/settings.py`, not anticipated at design time): `NUM_CTX = 8192` — the context window passed to `init_chat_model(..., num_ctx=...)`; Ollama's own default context window is too small once the planner/research/writer/critic prompts plus accumulated research content are all in play, truncating input silently. `MAX_PAGE_CHARS = 2000` — a per-fetched-page character cap applied in `search_web.fetch_page_text`, so one large result page can't dominate `content` or blow past the model's context budget.

---

## Build completion (2026-12-10)

- Offline suite: `pytest -m "not live"` — **38 passed**, every T-test and every chosen option's "what to check" sentence (table above) passing.
- Live suite: Ollama installed (winget), `llama3.1:8b` and `qwen2.5:14b` pulled, `ollama serve` run — `pytest -m live` — **L1, L2 both passed** against the real model stack.
- Real `python app.py --library` run on Pizza Shop, all 5 "Interrupt After State" checks cleared, driven end-to-end in a real browser (Playwright): planner → research_plan (2 turns, approved) → generate (rev 2) → reflect → research_critique (2 turns, one empty-query turn correctly droppable, one approved) → generate (rev 3) → **done** (`revision_number` 3, `count` 6, non-empty final draft). Demo server cleanly killed afterward.
- **Full test suite: 40/40 passing.** Nothing remains NOT RUN.

Confirm this checklist to begin the build.
