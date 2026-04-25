from __future__ import annotations

import argparse
import sys

from geobrief.pipeline import analyze_dataset
from geobrief.questions import assess_user_question
from geobrief.readers import DatasetReadError
from geobrief.report import render_question_assessment, render_report, write_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="geobrief",
        description="Semantic metadata and question-discovery engine for GIS datasets.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect = subparsers.add_parser("inspect", help="Analyze a CSV or GeoJSON dataset.")
    inspect.add_argument("path", help="Path to a CSV or GeoJSON dataset.")
    inspect.add_argument(
        "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="Report output format.",
    )
    inspect.add_argument("--output", "-o", help="Optional path to write the report.")
    inspect.add_argument(
        "--max-rows",
        type=int,
        default=5000,
        help="Maximum rows/features to inspect for lightweight profiling.",
    )

    ask = subparsers.add_parser(
        "ask",
        help="Check whether a natural-language GIS question is answerable from a dataset.",
    )
    ask.add_argument("path", help="Path to a CSV or GeoJSON dataset.")
    ask.add_argument("question", help="Question to assess.")
    ask.add_argument(
        "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="Output format.",
    )
    ask.add_argument(
        "--max-rows",
        type=int,
        default=5000,
        help="Maximum rows/features to inspect for lightweight profiling.",
    )

    serve = subparsers.add_parser("serve", help="Run the GeoBrief web frontend.")
    serve.add_argument("--host", default="127.0.0.1", help="Host for the local web server.")
    serve.add_argument("--port", type=int, default=8765, help="Port for the local web server.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "inspect":
        try:
            report = analyze_dataset(args.path, max_rows=args.max_rows)
            if args.output:
                write_report(report, args.output, args.format)
            else:
                sys.stdout.write(render_report(report, args.format))
            return 0
        except (DatasetReadError, ValueError) as exc:
            parser.error(str(exc))
            return 2

    if args.command == "ask":
        try:
            report = analyze_dataset(args.path, max_rows=args.max_rows)
            assessment = assess_user_question(report.metadata, args.question)
            sys.stdout.write(render_question_assessment(assessment, args.format))
            return 0
        except (DatasetReadError, ValueError) as exc:
            parser.error(str(exc))
            return 2

    if args.command == "serve":
        from geobrief.web import run_server

        run_server(args.host, args.port)
        return 0

    parser.error("Unknown command.")
    return 2
