"""T1 (library part), T7, T8 (R17)."""

from writer.settings import LIBRARY_DIR

EXPECTED = {
    "oven temperature": ["F1"],
    "first shop opened": ["F3"],
    "delivery began": ["F5"],
    "drivers vans": ["F6"],
    "bread morning": ["F4"],
    "hops haze": ["F8"],
    "pizza": ["F3", "F4"],
    "quantum": [],
}


def _tags(texts):
    return [t.split("]")[0].lstrip("[") for t in texts]


def test_library_has_five_sample_files():
    names = sorted(p.name for p in LIBRARY_DIR.iterdir())
    assert names == ["delivery.txt", "gardening.txt", "history.txt", "ipa.txt", "ovens.txt"]


def test_t7_expected_search_results(library_search):
    for query, expected in EXPECTED.items():
        out = library_search.search(query)
        assert _tags(out.texts) == expected, query
    # the planted unrelated document is never returned
    for query in EXPECTED:
        out = library_search.search(query)
        assert not any("F7" in t for t in out.texts)


def test_t8_pizza_returns_two_ranked_results(library_search):
    out = library_search.search("pizza")
    assert _tags(out.texts) == ["F3", "F4"]
