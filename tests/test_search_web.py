"""C3c: fake ddgs + fake fetch (what-to-check sentence for the chosen option)."""

from ddgs.exceptions import RatelimitException

from writer.search_web import WebSearch, fetch_page_text


class FakeDDGS:
    def __init__(self, results):
        self._results = results

    def __call__(self):
        return self

    def text(self, query, max_results=5):
        return self._results


class RaisingDDGS:
    def __call__(self):
        return self

    def text(self, query, max_results=5):
        raise RatelimitException("rate limited")


def fake_fetch_ok(url):
    return {
        "https://a.example/": "Heading one. Paragraph one text.",
        "https://b.example/": "Heading two. Paragraph two text.",
        "https://c.example/": "Heading three. Paragraph three text.",
    }[url]


def test_at_most_two_texts_per_query():
    results = [
        {"title": "a", "href": "https://a.example/", "body": "..."},
        {"title": "b", "href": "https://b.example/", "body": "..."},
        {"title": "c", "href": "https://c.example/", "body": "..."},
    ]
    ws = WebSearch(ddgs_factory=FakeDDGS(results), fetch=fake_fetch_ok, per_query=2)
    out = ws.search("pizza history")
    assert len(out.texts) == 2
    assert out.texts == ["Heading one. Paragraph one text.", "Heading two. Paragraph two text."]


def test_headings_and_paragraphs_only_whitespace_collapsed():
    html = """
    <html><body>
      <nav>Ignore this nav</nav>
      <script>var x = 1;</script>
      <h1>  Pizza   History </h1>
      <div>Ignore this div text</div>
      <p>Ovens   reach\nhigh temperatures.</p>
    </body></html>
    """

    import requests

    class FakeResp:
        status_code = 200
        headers = {"Content-Type": "text/html"}
        text = html

        def raise_for_status(self):
            pass

    def fake_get(url, timeout=None, headers=None):
        return FakeResp()

    orig_get = requests.get
    requests.get = fake_get
    try:
        text = fetch_page_text("https://x.example/")
    finally:
        requests.get = orig_get

    assert "Ignore this nav" not in text
    assert "Ignore this div text" not in text
    assert "Pizza History" in text
    assert "Ovens reach high temperatures." in text
    assert "  " not in text


def test_fetch_failure_is_reported_and_skips_that_page():
    results = [{"title": "a", "href": "https://bad.example/", "body": "..."}]

    def failing_fetch(url):
        raise ValueError("boom")

    ws = WebSearch(ddgs_factory=FakeDDGS(results), fetch=failing_fetch)
    out = ws.search("something")
    assert out.texts == []
    assert any("bad.example" in n for n in out.notices)


def test_search_refusal_is_reported_and_adds_nothing():
    ws = WebSearch(ddgs_factory=RaisingDDGS(), fetch=fake_fetch_ok)
    out = ws.search("something")
    assert out.texts == []
    assert len(out.notices) == 1
    assert "something" in out.notices[0]
