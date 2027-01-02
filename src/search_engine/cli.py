import argparse

from .ranking import RANKERS
from .snippets import build_snippet, format_cli_snippet
from .storage import JsonStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Search a JSON document collection.")
    parser.add_argument("index", help="Path to a JSON document collection")
    parser.add_argument("query", help="Search query")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument(
        "--ranking", choices=tuple(RANKERS), default="tfidf", help="Scoring method (default: tfidf)"
    )
    parser.add_argument(
        "--snippets",
        action="store_true",
        help="Show bounded snippets with matched terms highlighted.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    engine = JsonStore().load(args.index)
    parsed = engine.parser.parse(args.query) if args.snippets else None

    for result in engine.search(args.query, args.limit, ranking=args.ranking):
        document = engine.document(result.document_id)

        if parsed is not None:
            snippet = build_snippet(document.text, parsed.terms)
            text = format_cli_snippet(snippet)
        else:
            text = document.text

        print(f"{result.score:.6f}\t{result.document_id}\t{text}")


if __name__ == "__main__":
    main()
