import pytest

from search_engine.snippets import (
    build_snippet,
    format_cli_snippet,
    format_html_snippet,
)


def test_build_snippet_marks_all_case_insensitive_matches() -> None:
    snippet = build_snippet(
        "Python is useful. PYTHON scales.",
        ("python",),
    )

    assert format_cli_snippet(snippet) == (
        "[[Python]] is useful. [[PYTHON]] scales."
    )


def test_snippet_is_bounded_around_first_match() -> None:
    text = ("start " * 20) + "Python " + ("context " * 30) + "Python"

    snippet = build_snippet(text, ("python",), max_chars=40)

    assert len(snippet.text) <= 42
    assert snippet.text.startswith("…")
    assert snippet.text.endswith("…")
    assert format_cli_snippet(snippet).count("[[Python]]") == 1


def test_matching_uses_complete_tokens() -> None:
    snippet = build_snippet("pythonista Python", ("python",))

    assert format_cli_snippet(snippet) == "pythonista [[Python]]"


def test_no_matching_term_returns_unmarked_excerpt() -> None:
    snippet = build_snippet("Other searchable content.", ("python",))

    assert snippet.text == "Other searchable content."
    assert snippet.matches == ()
    assert format_cli_snippet(snippet) == snippet.text


def test_empty_text_returns_empty_snippet() -> None:
    snippet = build_snippet("", ("python",))

    assert snippet.text == ""
    assert snippet.matches == ()


def test_snippet_rejects_invalid_max_chars() -> None:
    with pytest.raises(ValueError, match="max_chars must be positive"):
        build_snippet("Python", ("python",), max_chars=0)


def test_snippet_rejects_invalid_text() -> None:
    with pytest.raises(TypeError, match="text must be a string"):
        build_snippet(123, ("python",))  # type: ignore[arg-type]


def test_html_formatter_highlights_matched_terms() -> None:
    snippet = build_snippet("Python is useful.", ("python",))

    assert format_html_snippet(snippet) == "<mark>Python</mark> is useful."


def test_html_formatter_escapes_document_content() -> None:
    text = '<script>alert("xss")</script> Python'
    snippet = build_snippet(text, ("python",))
    rendered = format_html_snippet(snippet)

    assert "<script>" not in rendered
    assert "</script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert "<mark>Python</mark>" in rendered


def test_long_matched_token_is_highlighted_when_truncated() -> None:
    snippet = build_snippet(
        "extraordinary",
        ("extraordinary",),
        max_chars=5,
    )

    assert snippet.text == "extra…"
    assert len(snippet.text) == 6
    assert format_cli_snippet(snippet) == "[[extra]]…"
    assert format_html_snippet(snippet) == "<mark>extra</mark>…"
