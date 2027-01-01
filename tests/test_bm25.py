from math import log
from pathlib import Path

import pytest

from search_engine.cli import main
from search_engine.engine import SearchEngine
from search_engine.ranking import BM25Ranker


def test_bm25_scores_and_saturates_term_frequency() -> None:
    engine = SearchEngine()
    engine.add(1, "red blue")
    engine.add(2, "red red")
    engine.add(3, "green blue")

    # All lengths equal the mean, so the denominator is frequency + 1.5.
    # With N=3 and df=2, IDF is ln(1 + 1.5/2.5).
    results = engine.search("red", ranking="bm25")
    assert [r.document_id for r in results] == [2, 1]
    assert [r.score for r in results] == pytest.approx([log(1.6) * 5 / 3.5, log(1.6)])


def test_bm25_normalizes_length_and_breaks_ties_by_id() -> None:
    engine = SearchEngine(ranker=BM25Ranker())
    engine.add(3, "red")
    engine.add(1, "red blue green yellow")
    engine.add(2, "red")
    results = engine.search("red")
    assert [r.document_id for r in results] == [2, 3, 1]
    assert results[0].score == results[1].score > results[2].score
    assert engine.search("red red") == results
    assert engine.search("red", limit=1) == results[:1]


def test_bm25_empty_index_and_missing_terms() -> None:
    engine = SearchEngine()
    assert engine.search("red", ranking="bm25") == []
    engine.add(1, "the and")
    assert BM25Ranker().score(["red"], 1, engine.index) == 0.0
    engine.add(2, "red blue")
    assert engine.index.average_document_length() == 1.0
    for query in ("", "unknown", "the"):
        assert engine.search(query, ranking="bm25") == []


@pytest.mark.parametrize("query", ["red AND blue", "red OR blue", '"red blue"'])
def test_bm25_preserves_candidates_and_default_ranker(query: str) -> None:
    engine = SearchEngine()
    engine.add(1, "red blue")
    engine.add(2, "blue red")
    engine.add(3, "red")
    original = engine.search(query)
    ranked = engine.search(query, ranking="bm25")
    assert {r.document_id for r in ranked} == {r.document_id for r in original}
    assert engine.search(query) == engine.search(query, ranking="tfidf") == original


def test_unknown_ranking_is_rejected() -> None:
    with pytest.raises(ValueError, match="ranking"):
        SearchEngine().search("red", ranking="invalid")


def test_cli_ranking_modes(monkeypatch, capsys) -> None:
    path = Path(__file__).resolve().parents[1] / "examples" / "documents.json"

    def search(*options: str) -> str:
        monkeypatch.setattr("sys.argv", ["search-engine", str(path), "python", *options])
        main()
        return capsys.readouterr().out

    assert search() == search("--ranking", "tfidf")
    assert search("--ranking", "bm25").startswith("0.679846\t1\tPython")
    with pytest.raises(SystemExit) as error:
        search("--ranking", "invalid")
    assert error.value.code == 2
    assert "invalid choice" in capsys.readouterr().err
