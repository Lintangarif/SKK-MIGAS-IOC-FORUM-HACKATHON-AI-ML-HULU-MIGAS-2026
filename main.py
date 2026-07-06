"""
CLI entrypoint for PTK 007 Compliance Audit without FastAPI.
"""

import argparse
import json

from audit_service import audit_pdf_file, audit_text, health_status


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PTK 007 Compliance Audit CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("health", help="Check local service health")

    pdf_parser = subparsers.add_parser("audit-pdf", help="Audit a PDF contract")
    pdf_parser.add_argument("file", help="Path to PDF file")
    pdf_parser.add_argument("--no-narrative", action="store_true", help="Disable LLM narrative")

    text_parser = subparsers.add_parser("audit-text", help="Audit contract text")
    text_parser.add_argument("text", help="Raw contract text")
    text_parser.add_argument("--no-narrative", action="store_true", help="Disable LLM narrative")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "health":
        print(json.dumps(health_status(), indent=2, ensure_ascii=False))
        return

    if args.command == "audit-pdf":
        with open(args.file, "rb") as input_file:
            file_bytes = input_file.read()
        result = audit_pdf_file(
            filename=args.file.split("/")[-1],
            file_bytes=file_bytes,
            narrative=not args.no_narrative,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return

    if args.command == "audit-text":
        result = audit_text(args.text, narrative=not args.no_narrative)
        print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
