from collections.abc import Iterable, Mapping

from .document import Document
from .index import InvertedIndex
from .query import QueryParser
from .ranking import RANKERS, Ranker, SearchResult, TfIdfRanker
from .tokenizer import Tokenizer


class SearchEngine:
    """Coordinate indexing, query parsing, and ranked retrieval."""

    def __init__(
        self,
        tokenizer: Tokenizer | None = None,
        ranker: Ranker | None = None,
    ) -> None:
        tokenizer = tokenizer or Tokenizer()
        self.index = InvertedIndex(tokenizer)
        self.parser = QueryParser(tokenizer)
        self.ranker = ranker or TfIdfRanker()

    def add(self, document_id: int, text: str, metadata: Mapping[str, str] | None = None) -> None:
        self.index.add(Document(document_id, text, metadata))

    def add_documents(self, documents: Iterable[Document]) -> None:
        self.index.add_many(documents)

    def search(
        self, query: str, limit: int = 10, *, ranking: str | None = None
    ) -> list[SearchResult]:
        """Optionally override the configured ranker for this query only."""
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise TypeError("limit must be an integer")
        if limit < 1:
            raise ValueError("limit must be positive")

        ranker = self.ranker
        if ranking is not None:
            if ranking not in RANKERS:
                raise ValueError(f"ranking must be one of: {', '.join(RANKERS)}")
            ranker = RANKERS[ranking]()

        parsed = self.parser.parse(query)
        candidates = self.parser.candidates(parsed, self.index)
        return ranker.rank(parsed.terms, candidates, self.index)[:limit]

    def document(self, document_id: int) -> Document:
        return self.index.document(document_id)

    def count(self) -> int:
        return self.index.document_count()
