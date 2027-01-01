import pytest

from search_engine.engine import SearchEngine
from search_engine.query import QueryMode, QueryParser


@pytest.fixture
def engine() -> SearchEngine:
    result = SearchEngine()
    result.add(1, "Python programming language")
    result.add(2, "Python search engine implementation")
    result.add(3, "C programming language")
    result.add(4, "Search systems use an inverted index")
    return result


def test_search_returns_matching_documents(engine: SearchEngine) -> None:
    results = engine.search("python")
    assert {result.document_id for result in results} == {1, 2}


def test_search_is_ranked(engine: SearchEngine) -> None:
    results = engine.search("search")
    assert results[0].document_id == 2


def test_and_query_requires_all_terms(engine: SearchEngine) -> None:
    assert [r.document_id for r in engine.search("python AND search")] == [2]


def test_lowercase_and_is_supported(engine: SearchEngine) -> None:
    assert [r.document_id for r in engine.search("python and search")] == [2]


def test_or_query_returns_union(engine: SearchEngine) -> None:
    assert {r.document_id for r in engine.search("python OR language")} == {1, 2, 3}


def test_lowercase_or_is_supported(engine: SearchEngine) -> None:
    assert {r.document_id for r in engine.search("python or language")} == {1, 2, 3}


def test_phrase_query_requires_adjacent_terms(engine: SearchEngine) -> None:
    results = engine.search('"search engine"')
    assert [r.document_id for r in results] == [2]


def test_phrase_query_can_be_combined_with_terms(engine: SearchEngine) -> None:
    results = engine.search('"programming language" python')
    assert [r.document_id for r in results] == [1]


def test_unmatched_quote_is_rejected() -> None:
    with pytest.raises(ValueError):
        QueryParser().parse('"python search')


def test_empty_query_returns_no_results(engine: SearchEngine) -> None:
    assert engine.search("") == []


@pytest.mark.parametrize("limit", [True, 1.5, "2", None])
def test_limit_must_be_an_integer(engine: SearchEngine, limit: object) -> None:
    with pytest.raises(TypeError, match="limit must be an integer"):
        engine.search("python", limit)  # type: ignore[arg-type]


def test_limit_must_be_positive(engine: SearchEngine) -> None:
    with pytest.raises(ValueError, match="limit must be positive"):
        engine.search("python", 0)


def test_or_query_can_combine_terms_with_a_phrase(engine: SearchEngine) -> None:
    results = engine.search('language OR "search engine"')
    assert {result.document_id for result in results} == {1, 2, 3}


def test_boolean_words_inside_phrases_are_not_operators() -> None:
    query = QueryParser().parse('"python AND search OR engine"')
    assert query.phrases == (("python", "search", "engine"),)
    assert not query.has_or


def test_mixed_boolean_operators_are_rejected() -> None:
    with pytest.raises(ValueError):
        QueryParser().parse("python AND search OR engine")


def test_query_parser_exposes_mode() -> None:
    assert QueryParser().parse("python AND search").mode is QueryMode.ALL


def test_phrase_query_does_not_match_reordered_terms(engine: SearchEngine) -> None:
    assert engine.search('"engine search"') == []


def test_phrase_query_matches_repeated_terms() -> None:
    repeated = SearchEngine()
    repeated.add(1, "very very fast search")
    repeated.add(2, "very fast search")
    assert [result.document_id for result in repeated.search('"very very"')] == [1]


def test_phrase_query_uses_the_positional_index(engine: SearchEngine) -> None:
    assert engine.index.positions("search", 2) == (1,)
    assert engine.index.contains_phrase(2, ("search", "engine"))
    assert [result.document_id for result in engine.search('"search engine"')] == [2]
