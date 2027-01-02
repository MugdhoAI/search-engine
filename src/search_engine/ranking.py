from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from math import log, log1p

from .index import InvertedIndex


@dataclass(frozen=True, slots=True)
class SearchResult:
    document_id: int
    score: float


class Ranker(ABC):
    @abstractmethod
    def score(self, query_terms: Iterable[str], document_id: int, index: InvertedIndex) -> float:
        """Score one candidate document."""

    def rank(
        self,
        query_terms: Iterable[str],
        candidates: Iterable[int],
        index: InvertedIndex,
    ) -> list[SearchResult]:
        terms = tuple(query_terms)
        results = [
            SearchResult(document_id, self.score(terms, document_id, index))
            for document_id in candidates
        ]
        results = [result for result in results if result.score > 0.0]
        return sorted(results, key=lambda result: (-result.score, result.document_id))


class TfIdfRanker(Ranker):
    """Rank documents with normalized TF IDF scores."""

    def score(self, query_terms: Iterable[str], document_id: int, index: InvertedIndex) -> float:
        terms = list(dict.fromkeys(query_terms))
        if not terms or index.document_count() == 0:
            return 0.0

        document_length = index.document_length(document_id)
        if document_length == 0:
            return 0.0

        score = 0.0
        total_documents = index.document_count()

        for term in terms:
            frequency = index.term_frequency(term, document_id)
            if frequency == 0:
                continue
            document_frequency = index.document_frequency(term)
            if document_frequency == 0:
                continue
            tf = frequency / document_length
            idf = log((total_documents + 1) / (document_frequency + 1)) + 1.0
            score += tf * idf

        return score


class BM25Ranker(Ranker):
    """BM25 with term-frequency saturation (k1) and length normalization (b)."""

    def score(self, query_terms: Iterable[str], document_id: int, index: InvertedIndex) -> float:
        average = index.average_document_length()
        if not average:
            return 0.0

        k1, b = 1.5, 0.75
        length_ratio = index.document_length(document_id) / average
        normalization = k1 * (1 - b + b * length_ratio)
        total = index.document_count()
        score = 0.0
        for term in dict.fromkeys(query_terms):
            frequency = index.term_frequency(term, document_id)
            if not frequency:
                continue
            df = index.document_frequency(term)
            idf = log1p((total - df + 0.5) / (df + 0.5))
            score += idf * frequency * (k1 + 1) / (frequency + normalization)
        return score


RANKERS = {"tfidf": TfIdfRanker, "bm25": BM25Ranker}
