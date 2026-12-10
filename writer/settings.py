"""Every constant the build depends on, in one place (resolved-decisions.md)."""

import os
from pathlib import Path

MODEL_ID = "llama3.1:8b"
# Researcher roles get their own, larger model: llama3.1:8b was confirmed (live
# testing, 2026-12-10) to drop into plain-text tool-call formatting once given
# a real, full-length plan, silently producing zero search queries. See
# resolved-decisions.md.
RESEARCHER_MODEL_ID = "qwen2.5:14b"
TEMPERATURE = 0
NUM_CTX = 8192
OLLAMA_BASE_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434")

MAX_REVISIONS_DEFAULT = 2
REVISION_START = 1
STEP_LIMIT_PER_THREAD = 10
RESEARCH_MAX_TURNS = 5
RESULTS_PER_QUERY = 2

DDGS_MAX_RESULTS = 5
FETCH_TIMEOUT = 10
MAX_PAGE_CHARS = 2000

SNAPSHOT_CUT_TEXT = 80
SNAPSHOT_CUT_CONTENT = 20
LIVE_OUTPUT_LINES = 5
DEFAULT_TOPIC = "Pizza Shop"

ROOT_DIR = Path(__file__).resolve().parent.parent
LIBRARY_DIR = ROOT_DIR / "library"

BLOG_FORM = "800-word blog post"
