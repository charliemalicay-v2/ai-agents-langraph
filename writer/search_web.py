"""C3c: an ordinary keyless web search (DuckDuckGo via `ddgs`), fetching pages
ourselves (requests + BeautifulSoup) and keeping heading/paragraph text."""

import re

import requests
from bs4 import BeautifulSoup
from ddgs import DDGS
from ddgs.exceptions import DDGSException

from .search_types import SearchOutcome
from .settings import DDGS_MAX_RESULTS, FETCH_TIMEOUT, MAX_PAGE_CHARS, RESULTS_PER_QUERY

_USER_AGENT = "Mozilla/5.0 (compatible; writer-app/0.1; +local research tool)"
_HEADING_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6", "p"]


def fetch_page_text(url: str) -> str:
    resp = requests.get(url, timeout=FETCH_TIMEOUT, headers={"User-Agent": _USER_AGENT})
    resp.raise_for_status()
    content_type = resp.headers.get("Content-Type", "")
    if "html" not in content_type and content_type:
        raise ValueError(f"not an HTML page: {content_type}")
    soup = BeautifulSoup(resp.text, "html.parser")
    pieces = [tag.get_text(" ", strip=True) for tag in soup.find_all(_HEADING_TAGS)]
    text = " ".join(p for p in pieces if p)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_PAGE_CHARS]


class WebSearch:
    """Stand-in-free, real search (C3c): DuckDuckGo results, each page fetched
    and reduced to heading/paragraph text ourselves."""

    def __init__(self, ddgs_factory=DDGS, fetch=fetch_page_text, max_results=DDGS_MAX_RESULTS, per_query=RESULTS_PER_QUERY):
        self.ddgs_factory = ddgs_factory
        self.fetch = fetch
        self.max_results = max_results
        self.per_query = per_query

    def search(self, query: str) -> SearchOutcome:
        try:
            results = self.ddgs_factory().text(query, max_results=self.max_results)
        except DDGSException as exc:
            return SearchOutcome(texts=[], notices=[f"Search refused/failed for '{query}': {exc}"])
        except requests.exceptions.RequestException as exc:
            return SearchOutcome(texts=[], notices=[f"Search refused/failed for '{query}': {exc}"])

        if not results:
            return SearchOutcome(texts=[], notices=[f"No results for '{query}'"])

        texts: list[str] = []
        notices: list[str] = []
        for result in results:
            if len(texts) >= self.per_query:
                break
            url = result.get("href", "")
            if not url:
                continue
            try:
                text = self.fetch(url)
            except Exception as exc:  # noqa: BLE001 - any fetch failure is reported, never silent
                notices.append(f"Could not fetch '{url}': {exc}")
                continue
            if text:
                texts.append(text)
            else:
                notices.append(f"No usable text at '{url}'")

        if not texts and not notices:
            notices.append(f"No results for '{query}'")
        return SearchOutcome(texts=texts, notices=notices)
