from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence

from .document import Document
from .tokenizer import Tokenizer


class InvertedIndex:
    """Map terms to documents and term frequencies."""

    def __init__(self, tokenizer: Tokenizer | None = None) -> None:
        self.tokenizer = tokenizer or Tokenizer()
        self._postings: dict[str, dict[int, int]] = defaultdict(dict)
        self._positions: dict[str, dict[int, list[int]]] = defaultdict(dict)
        self._documents: dict[int, Document] = {}
        self._lengths: dict[int, int] = {}
        self._total_length = 0

    def add(self, document: Document) -> None:
        if document.document_id in self._documents:
            raise ValueError(f"document {document.document_id} already exists")
        terms = self.tokenizer.tokenize(document.text)
        frequencies = Counter(terms)
        self._documents[document.document_id] = document
        self._lengths[document.document_id] = len(terms)
        self._total_length += len(terms)
        for position, term in enumerate(terms):
            self._positions[term].setdefault(document.document_id, []).append(position)
        for term, frequency in frequencies.items():
            self._postings[term][document.document_id] = frequency

    def add_many(self, documents: Iterable[Document]) -> None:
        for document in documents:
            self.add(document)

    def postings(self, term: str) -> Mapping[int, int]:
        return dict(self._postings.get(term.casefold(), {}))

    def terms(self) -> list[str]:
        return sorted(self._postings)

    def document(self, document_id: int) -> Document:
        return self._documents[document_id]

    def documents(self) -> list[Document]:
        return list(self._documents.values())

    def document_count(self) -> int:
        return len(self._documents)

    def document_frequency(self, term: str) -> int:
        return len(self._postings.get(term.casefold(), {}))

    def term_frequency(self, term: str, document_id: int) -> int:
        return self._postings.get(term.casefold(), {}).get(document_id, 0)

    def document_length(self, document_id: int) -> int:
        return self._lengths[document_id]

    def average_document_length(self) -> float:
        """Mean searchable length, including documents with no indexed terms."""
        return self._total_length / self.document_count() if self._documents else 0.0

    def positions(self, term: str, document_id: int) -> tuple[int, ...]:
        """Token positions of a term in one document, in reading order."""
        return tuple(self._positions.get(term.casefold(), {}).get(document_id, ()))

    def contains_phrase(self, document_id: int, phrase: Sequence[str]) -> bool:
        """True when the phrase's terms appear as consecutive tokens in the document.

        The check runs on stored positions, so a phrase query no longer has to
        re-tokenize each candidate document's text.
        """
        terms = [term.casefold() for term in phrase]
        if not terms:
            return False
        starts = self._positions.get(terms[0], {}).get(document_id)
        if not starts:
            return False
        if len(terms) == 1:
            return True
        following = []
        for term in terms[1:]:
            positions = self._positions.get(term, {}).get(document_id)
            if not positions:
                return False
            following.append(set(positions))
        for start in starts:
            if all(start + offset in following[offset - 1] for offset in range(1, len(terms))):
                return True
        return False

    def phrase_documents(self, phrase: Sequence[str]) -> set[int]:
        """Document ids containing the phrase, found through the positional postings."""
        terms = [term.casefold() for term in phrase]
        if not terms:
            return set()
        return {
            document_id
            for document_id in self._postings.get(terms[0], {})
            if self.contains_phrase(document_id, terms)
        }
