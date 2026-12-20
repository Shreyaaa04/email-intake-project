"""Command-line interface: python -m intake extract <file>"""
import argparse
import os
import sys

from google import genai

from intake.extract import ExtractionError, extract_record


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="intake", description="Document intake service")
    sub = parser.add_subparsers(dest="command", required=True)

    extract = sub.add_parser("extract", help="Extract a structured record from an email file")
    extract.add_argument("path", help="Path to the email text file, or - for stdin")

    args = parser.parse_args(argv)

    if args.path == "-":
        email_text = sys.stdin.read()
    else:
        try:
            with open(args.path, encoding="utf-8") as f:
                email_text = f.read()
        except OSError as err:
            print(f"Cannot read {args.path}: {err}", file=sys.stderr)
            return 1

    email_text = email_text.strip()
    if not email_text:
        print("The email is empty.", file=sys.stderr)
        return 1

    if not os.environ.get("GEMINI_API_KEY"):
        print("Set GEMINI_API_KEY first.", file=sys.stderr)
        return 1

    client = genai.Client()
    try:
        record = extract_record(email_text, client.interactions)
    except ExtractionError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 2

    print(record.model_dump_json(indent=2))
    return 0
