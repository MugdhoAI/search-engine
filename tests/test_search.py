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


@pytest.fixture
def exclusion_engine() -> SearchEngine:
    result = SearchEngine()
    result.add(1, "Python programming language")
    result.add(2, "Python snake handling language")
    result.add(3, "Python search engine")
    result.add(4, "Python web framework guide")
    result.add(5, "Python web search framework")
    return result


def test_not_excludes_documents_with_the_term(exclusion_engine: SearchEngine) -> None:
    results = exclusion_engine.search("python NOT snake")
    assert {result.document_id for result in results} == {1, 3, 4, 5}


def test_lowercase_not_is_supported(exclusion_engine: SearchEngine) -> None:
    results = exclusion_engine.search("python not snake")
    assert {result.document_id for result in results} == {1, 3, 4, 5}


def test_not_can_come_before_the_positive_terms(exclusion_engine: SearchEngine) -> None:
    results = exclusion_engine.search("NOT snake python")
    assert {result.document_id for result in results} == {1, 3, 4, 5}


def test_not_excludes_documents_with_the_phrase(exclusion_engine: SearchEngine) -> None:
    # Document 5 contains both words but not adjacent, so it stays.
    results = exclusion_engine.search('python NOT "web framework"')
    assert {result.document_id for result in results} == {1, 2, 3, 5}


def test_not_combined_with_and(exclusion_engine: SearchEngine) -> None:
    results = exclusion_engine.search("python AND search NOT framework")
    assert [result.document_id for result in results] == [3]
    results = exclusion_engine.search("python AND NOT snake")
    assert {result.document_id for result in results} == {1, 3, 4, 5}


def test_not_combined_with_or(exclusion_engine: SearchEngine) -> None:
    # Document 2 matches the OR through "language" but is still excluded.
    results = exclusion_engine.search("search OR language NOT snake")
    assert {result.document_id for result in results} == {1, 3, 5}


def test_not_combined_with_a_positive_phrase(exclusion_engine: SearchEngine) -> None:
    results = exclusion_engine.search('"search engine" NOT snake')
    assert [result.document_id for result in results] == [3]
    assert exclusion_engine.search('"search engine" NOT python') == []


def test_not_with_an_unknown_term_has_no_effect(exclusion_engine: SearchEngine) -> None:
    plain = exclusion_engine.search("python")
    excluded = exclusion_engine.search("python NOT unknownterm")
    assert [(result.document_id, result.score) for result in excluded] == [
        (result.document_id, result.score) for result in plain
    ]


def test_excluded_terms_do_not_contribute_to_scoring(
    exclusion_engine: SearchEngine,
) -> None:
    plain = {result.document_id: result.score for result in exclusion_engine.search("python")}
    excluded = exclusion_engine.search("python NOT snake")
    assert excluded
    for result in excluded:
        assert result.score == plain[result.document_id]

    query = QueryParser().parse('python NOT snake NOT "web framework"')
    assert query.terms == ("python",)
    assert query.excluded_terms == ("snake",)
    assert query.excluded_phrases == (("web", "framework"),)


def test_not_only_query_is_rejected(exclusion_engine: SearchEngine) -> None:
    with pytest.raises(ValueError, match="at least one positive"):
        exclusion_engine.search("NOT snake")
    with pytest.raises(ValueError, match="at least one positive"):
        QueryParser().parse('NOT "web framework"')
    # A stop word is not a positive term either.
    with pytest.raises(ValueError, match="at least one positive"):
        QueryParser().parse("the NOT snake")


def test_doubled_not_cancels_out(exclusion_engine: SearchEngine) -> None:
    plain = exclusion_engine.search("python")
    doubled = exclusion_engine.search("NOT NOT python")
    assert [result.document_id for result in doubled] == [
        result.document_id for result in plain
    ]
    query = QueryParser().parse("python NOT NOT snake")
    assert query.terms == ("python", "snake")
    assert query.excluded_terms == ()


@pytest.mark.parametrize(
    "raw_query",
    ["python NOT", "NOT", "python NOT AND search", "python NOT OR search"],
)
def test_malformed_not_is_rejected(raw_query: str) -> None:
    with pytest.raises(ValueError, match="NOT must be followed by"):
        QueryParser().parse(raw_query)


def test_not_inside_a_phrase_is_not_an_operator() -> None:
    query = QueryParser().parse('"python NOT snake"')
    assert query.phrases == (("python", "not", "snake"),)
    assert query.excluded_terms == ()
    assert query.excluded_phrases == ()


def test_excluding_a_positive_term_returns_no_results(
    exclusion_engine: SearchEngine,
) -> None:
    assert exclusion_engine.search("python NOT python") == []


def test_excluded_stop_word_has_no_effect(exclusion_engine: SearchEngine) -> None:
    plain = exclusion_engine.search("python")
    excluded = exclusion_engine.search("python NOT the")
    assert [result.document_id for result in excluded] == [
        result.document_id for result in plain
    ]


def test_mixed_and_or_is_still_rejected_with_not() -> None:
    with pytest.raises(ValueError, match="mixing AND and OR"):
        QueryParser().parse("python AND search OR engine NOT snake")
