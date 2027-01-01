import pytest

from search_engine.document import Document
from search_engine.index import InvertedIndex


def test_index_stores_term_frequencies() -> None:
    index = InvertedIndex()
    index.add(Document(1, "Python Python search"))
    assert index.postings("python") == {1: 2}
    assert index.term_frequency("search", 1) == 1
    assert index.document_frequency("python") == 1


def test_duplicate_document_ids_are_rejected() -> None:
    index = InvertedIndex()
    index.add(Document(1, "first"))
    with pytest.raises(ValueError):
        index.add(Document(1, "second"))


@pytest.mark.parametrize("document_id", [True, 1.5, "1"])
def test_document_rejects_non_integer_ids(document_id: object) -> None:
    with pytest.raises(TypeError, match="document_id must be an integer"):
        Document(document_id, "text")  # type: ignore[arg-type]


def test_document_rejects_non_string_text() -> None:
    with pytest.raises(TypeError, match="text must be a string"):
        Document(1, None)  # type: ignore[arg-type]


@pytest.mark.parametrize("metadata", [{"source": 1}, ["source"], "source"])
def test_document_rejects_invalid_metadata(metadata: object) -> None:
    with pytest.raises(TypeError, match="metadata must be a mapping of strings to strings"):
        Document(1, "text", metadata)  # type: ignore[arg-type]


def test_document_length_counts_searchable_terms() -> None:
    index = InvertedIndex()
    index.add(Document(1, "the quick fox"))
    assert index.document_length(1) == 2


def test_index_stores_token_positions() -> None:
    index = InvertedIndex()
    index.add(Document(1, "the quick brown fox jumps over the lazy dog"))
    # Stop words are dropped before positions are recorded.
    assert index.positions("quick", 1) == (0,)
    assert index.positions("fox", 1) == (2,)
    assert index.positions("missing", 1) == ()


def test_contains_phrase_uses_positions_for_adjacency() -> None:
    index = InvertedIndex()
    index.add(Document(1, "a search engine implementation"))
    index.add(Document(2, "an engine search implementation"))
    index.add(Document(3, "search based engine"))
    assert index.contains_phrase(1, ("search", "engine"))
    assert not index.contains_phrase(2, ("search", "engine"))
    assert not index.contains_phrase(3, ("search", "engine"))


def test_contains_phrase_handles_repeated_terms() -> None:
    index = InvertedIndex()
    index.add(Document(1, "very very fast"))
    index.add(Document(2, "very fast"))
    assert index.contains_phrase(1, ("very", "very"))
    assert not index.contains_phrase(2, ("very", "very"))


def test_contains_phrase_matches_a_single_term() -> None:
    index = InvertedIndex()
    index.add(Document(1, "python"))
    assert index.contains_phrase(1, ("python",))
    assert not index.contains_phrase(2, ("python",))


def test_phrase_documents_returns_only_adjacent_matches() -> None:
    index = InvertedIndex()
    index.add(Document(1, "python search engine"))
    index.add(Document(2, "python based search engine"))
    assert index.phrase_documents(("python", "search")) == {1}
    assert index.phrase_documents(("search", "engine")) == {1, 2}
    assert index.phrase_documents(()) == set()
