import unicodedata
from dataclasses import dataclass
from enum import Enum

from .index import InvertedIndex
from .tokenizer import Tokenizer


class QueryMode(str, Enum):
    ANY = "any"
    ALL = "all"


@dataclass(frozen=True, slots=True)
class Query:
    terms: tuple[str, ...]
    mode: QueryMode = QueryMode.ANY
    phrases: tuple[tuple[str, ...], ...] = ()
    unquoted_terms: tuple[str, ...] = ()
    has_or: bool = False
    excluded_terms: tuple[str, ...] = ()
    excluded_phrases: tuple[tuple[str, ...], ...] = ()


# One lexical item of a raw query: ("phrase", text inside the quotes) or
# ("word", a run of token characters). Operators are recognised from word
# items, so a word inside a quoted phrase is never an operator.
_Item = tuple[str, str]

_OPERATORS = frozenset({"and", "or", "not"})


def _is_word_char(char: str) -> bool:
    # Letters, numbers, and combining marks, mirroring the tokenizer, plus
    # underscore so that e.g. "foo_and_bar" stays one word (and its "and"
    # is not an operator) exactly as before.
    return char == "_" or unicodedata.category(char)[0] in "LNM"


def _scan(raw_query: str) -> list[_Item]:
    items: list[_Item] = []
    index = 0
    while index < len(raw_query):
        char = raw_query[index]
        if char == '"':
            end = raw_query.find('"', index + 1)
            # parse() rejects an unmatched quote before scanning.
            items.append(("phrase", raw_query[index + 1 : end]))
            index = end + 1
        elif _is_word_char(char):
            end = index + 1
            while end < len(raw_query):
                following = raw_query[end]
                if _is_word_char(following) or (
                    following == "'"
                    and end + 1 < len(raw_query)
                    and _is_word_char(raw_query[end + 1])
                ):
                    end += 1
                else:
                    break
            items.append(("word", raw_query[index:end]))
            index = end
        else:
            index += 1
    return items


class QueryParser:
    """Parse simple boolean and quoted phrase queries.

    ``AND`` and ``OR`` combine positive terms and phrases and cannot be
    mixed. ``NOT`` binds most tightly: it applies to the single term or
    quoted phrase that follows it, and documents matching that term or
    phrase are excluded from the results of the positive part of the
    query. Operators are case-insensitive, so lowercase ``not`` excludes
    just like ``NOT``. Excluded terms and phrases never contribute to
    ranking.

    Edge cases:

    - A query with exclusions but no positive term or phrase (for
      example ``NOT snake``) is rejected with ``ValueError``.
    - ``NOT`` with an unknown term excludes nothing, so the positive
      part of the query behaves as if the exclusion were absent.
    - A doubled ``NOT NOT`` cancels out: the following term or phrase is
      positive again.
    - A trailing ``NOT``, or ``NOT`` followed by ``AND``/``OR``, is
      rejected with ``ValueError``.
    - An excluded stop word (for example ``python NOT the``) tokenizes
      to nothing and therefore excludes nothing.
    """

    def __init__(self, tokenizer: Tokenizer | None = None) -> None:
        self.tokenizer = tokenizer or Tokenizer()

    def parse(self, raw_query: str) -> Query:
        if not isinstance(raw_query, str):
            raise TypeError("query must be a string")

        if raw_query.count('"') % 2:
            raise ValueError("unmatched quote in query")

        items = _scan(raw_query)
        has_and = any(_is_operator(item, "and") for item in items)
        has_or = any(_is_operator(item, "or") for item in items)
        if has_and and has_or:
            raise ValueError("mixing AND and OR is not supported")

        unquoted_terms: list[str] = []
        phrases: list[tuple[str, ...]] = []
        excluded_terms: list[str] = []
        excluded_phrases: list[tuple[str, ...]] = []

        index = 0
        while index < len(items):
            kind, text = items[index]
            if _is_operator(items[index], "not"):
                # Consecutive NOTs cancel in pairs: NOT NOT term is a
                # positive term, NOT NOT NOT term excludes it.
                negations = 0
                while index < len(items) and _is_operator(items[index], "not"):
                    negations += 1
                    index += 1
                if index >= len(items) or _is_any_operator(items[index]):
                    raise ValueError("NOT must be followed by a term or quoted phrase")
                kind, text = items[index]
                index += 1
                if negations % 2:
                    self._collect_excluded(text, kind, excluded_terms, excluded_phrases)
                else:
                    self._collect_positive(text, kind, unquoted_terms, phrases)
            elif _is_any_operator(items[index]):
                index += 1
            else:
                index += 1
                self._collect_positive(text, kind, unquoted_terms, phrases)

        unique_unquoted = tuple(dict.fromkeys(unquoted_terms))
        unique_phrases = tuple(phrases)
        phrase_terms = tuple(term for phrase in unique_phrases for term in phrase)
        all_terms = tuple(dict.fromkeys((*unique_unquoted, *phrase_terms)))
        unique_excluded_terms = tuple(dict.fromkeys(excluded_terms))
        unique_excluded_phrases = tuple(dict.fromkeys(excluded_phrases))

        if (unique_excluded_terms or unique_excluded_phrases) and not all_terms:
            raise ValueError(
                "query must contain at least one positive term or phrase; "
                "NOT only excludes documents"
            )

        mode = (
            QueryMode.ALL
            if has_and or (unique_phrases and unique_unquoted and not has_or)
            else QueryMode.ANY
        )
        return Query(
            terms=all_terms,
            mode=mode,
            phrases=unique_phrases,
            unquoted_terms=unique_unquoted,
            has_or=has_or,
            excluded_terms=unique_excluded_terms,
            excluded_phrases=unique_excluded_phrases,
        )

    def _collect_positive(
        self,
        text: str,
        kind: str,
        unquoted_terms: list[str],
        phrases: list[tuple[str, ...]],
    ) -> None:
        if kind == "phrase":
            # An empty pair of quotes was not a phrase before NOT existed,
            # so it still contributes nothing.
            if text:
                phrases.append(tuple(self.tokenizer.tokenize(text)))
        else:
            unquoted_terms.extend(self.tokenizer.normalize_query(text))

    def _collect_excluded(
        self,
        text: str,
        kind: str,
        excluded_terms: list[str],
        excluded_phrases: list[tuple[str, ...]],
    ) -> None:
        if kind == "phrase":
            phrase = tuple(self.tokenizer.tokenize(text))
            if phrase:
                excluded_phrases.append(phrase)
        else:
            excluded_terms.extend(self.tokenizer.normalize_query(text))

    def candidates(self, query: Query, index: InvertedIndex) -> set[int]:
        if not query.terms:
            return set()

        candidates = self._positive_candidates(query, index)

        for term in query.excluded_terms:
            # An unknown excluded term has no postings, so it removes
            # nothing.
            candidates.difference_update(index.postings(term))

        for phrase in query.excluded_phrases:
            if phrase:
                candidates = {
                    document_id
                    for document_id in candidates
                    if not self._contains_phrase(
                        self.tokenizer.tokenize(index.document(document_id).text),
                        phrase,
                    )
                }
        return candidates

    def _positive_candidates(self, query: Query, index: InvertedIndex) -> set[int]:
        if query.has_or and query.phrases:
            candidates: set[int] = set()
            for term in query.unquoted_terms:
                candidates.update(index.postings(term))

            for phrase in query.phrases:
                if phrase:
                    candidates.update(
                        document.document_id
                        for document in index.documents()
                        if self._contains_phrase(
                            self.tokenizer.tokenize(document.text),
                            phrase,
                        )
                    )
            return candidates

        posting_sets = [set(index.postings(term)) for term in query.terms]
        if query.mode is QueryMode.ALL:
            candidates = set.intersection(*posting_sets)
        else:
            candidates = set.union(*posting_sets)

        for phrase in query.phrases:
            if phrase:
                candidates = {
                    document_id
                    for document_id in candidates
                    if self._contains_phrase(
                        self.tokenizer.tokenize(index.document(document_id).text),
                        phrase,
                    )
                }
        return candidates

    @staticmethod
    def _contains_phrase(tokens: list[str], phrase: tuple[str, ...]) -> bool:
        size = len(phrase)
        return any(tokens[i : i + size] == list(phrase) for i in range(len(tokens) - size + 1))


def _is_operator(item: _Item, operator: str) -> bool:
    kind, text = item
    return kind == "word" and text.casefold() == operator


def _is_any_operator(item: _Item) -> bool:
    kind, text = item
    return kind == "word" and text.casefold() in _OPERATORS
