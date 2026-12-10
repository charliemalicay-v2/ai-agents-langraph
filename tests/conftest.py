import pytest

from writer.core import WriterApp
from writer.models import OllamaProvider
from writer.search_local import LibrarySearch
from writer.settings import LIBRARY_DIR
from .stand_ins import StandInProvider


def keep_all(payload: dict) -> list:
    return list(payload["queries"])


@pytest.fixture
def library_search():
    return LibrarySearch(LIBRARY_DIR)


@pytest.fixture
def stand_in_provider():
    return StandInProvider()


@pytest.fixture
def app(library_search):
    return WriterApp(StandInProvider(), library_search, approver=keep_all)


@pytest.fixture
def manual_app(library_search):
    return WriterApp(StandInProvider(), library_search, approver=None)


class SpySearch:
    def __init__(self, backend):
        self.backend = backend
        self.queries: list = []

    def search(self, query: str):
        self.queries.append(query)
        return self.backend.search(query)


@pytest.fixture
def spy_search(library_search):
    return SpySearch(library_search)


@pytest.fixture
def ollama_available():
    provider = OllamaProvider()
    err = provider.check()
    if err:
        pytest.skip(err)
