import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from html import escape


@dataclass(frozen=True, slots=True)
class Snippet:
    """A bounded text excerpt and the positions of its matched terms."""

    text: str
    matches: tuple[tuple[int, int], ...]


def _is_token_char(char: str) -> bool:
    return unicodedata.category(char)[0] in "LNM"


def _token_spans(text: str) -> list[tuple[int, int]]:
    """Return the start and end positions of tokens in the original text."""
    spans: list[tuple[int, int]] = []
    start: int | None = None

    for index, char in enumerate(text):
        if _is_token_char(char):
            if start is None:
                start = index
        elif (
            char == "'"
            and start is not None
            and index + 1 < len(text)
            and _is_token_char(text[index + 1])
        ):
            continue
        elif start is not None:
            spans.append((start, index))
            start = None

    if start is not None:
        spans.append((start, len(text)))

    return spans


def build_snippet(
    text: str,
    terms: Iterable[str],
    max_chars: int = 260,
) -> Snippet:
    """Extract a bounded excerpt around the first matched token."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    if isinstance(max_chars, bool) or not isinstance(max_chars, int):
        raise TypeError("max_chars must be an integer")
    if max_chars < 1:
        raise ValueError("max_chars must be positive")

    if isinstance(terms, str):
        raise TypeError("terms must be an iterable of strings")

    normalized_terms: set[str] = set()
    for term in terms:
        if not isinstance(term, str):
            raise TypeError("terms must contain strings")
        if term:
            normalized_terms.add(term.casefold())

    if not text:
        return Snippet("", ())

    matching_spans = [
        (start, end)
        for start, end in _token_spans(text)
        if text[start:end].casefold() in normalized_terms
    ]

    if matching_spans:
        first_start, first_end = matching_spans[0]
        match_length = first_end - first_start

        if match_length <= max_chars:
            start = max(0, first_start - max_chars // 4)
            if start + max_chars < first_end:
                start = first_end - max_chars
        else:
            start = first_start
    else:
        start = 0

    end = min(len(text), start + max_chars)

    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text) else ""
    excerpt = prefix + text[start:end] + suffix
    offset = len(prefix)

    excerpt_matches = tuple(
        (
            max(match_start, start) - start + offset,
            min(match_end, end) - start + offset,
        )
        for match_start, match_end in matching_spans
        if max(match_start, start) < min(match_end, end)
    )

    return Snippet(excerpt, excerpt_matches)


def format_cli_snippet(snippet: Snippet) -> str:
    """Mark matched terms using plain-text delimiters for CLI output."""
    parts: list[str] = []
    cursor = 0

    for start, end in snippet.matches:
        parts.append(snippet.text[cursor:start])
        parts.append("[[")
        parts.append(snippet.text[start:end])
        parts.append("]]")
        cursor = end

    parts.append(snippet.text[cursor:])
    return "".join(parts)


def format_html_snippet(snippet: Snippet) -> str:
    """Render matched terms with safe HTML highlighting."""
    parts: list[str] = []
    cursor = 0

    for start, end in snippet.matches:
        parts.append(escape(snippet.text[cursor:start]))
        parts.append("<mark>")
        parts.append(escape(snippet.text[start:end]))
        parts.append("</mark>")
        cursor = end

    parts.append(escape(snippet.text[cursor:]))
    return "".join(parts)
