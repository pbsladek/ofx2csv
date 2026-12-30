#!/usr/bin/env -S uv run
"""Convert OFX and QFX transactions and investment positions to CSV or JSON."""

# Based on whistler/ofx2csv.py, https://gist.github.com/whistler/e7c21c70d1cbb9c4b15d
# NKN: Modified to export transactions and positions separately.

import argparse
import csv
import re
import sys
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from glob import glob
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

import simplejson
from ofxparse import Account, OfxParser

Row = dict[str, str | Decimal | int]


def read_statement(path: Path):
    data = path.read_bytes().removeprefix(b"\xef\xbb\xbf").lstrip()
    if data.startswith(b"<"):
        # ofxparse defaults to ASCII without an OFX 1.x encoding header.
        data = re.sub(rb"^<\?xml\b.*?\?>", b"", data, count=1, flags=re.DOTALL)
        data = b"ENCODING:UTF-8\n\n" + data
    else:
        header, separator, body = data.partition(b"<")
        # ofxparse attempts to look up NONE as a codec before normalizing headers.
        header = re.sub(
            rb"(?im)^(?:ENCODING|CHARSET):[ \t]*NONE[ \t]*\r?\n", b"", header
        )
        data = header + separator + body

    try:
        ofx = OfxParser.parse(BytesIO(data))
    except Exception as error:
        raise ValueError(
            f"Cannot parse OFX/QFX data ({type(error).__name__})"
        ) from error
    if not ofx.accounts:
        raise ValueError("No accounts found in statement")
    return ofx


def fields(obj) -> Row:
    attributes = vars(obj)
    if isinstance(obj, Account):
        attributes = dict(attributes, number=obj.number)
        del attributes["type"]

    result = {}
    for key, value in sorted(attributes.items()):
        if isinstance(value, datetime):
            value = value.strftime("%m/%d/%Y")
        if isinstance(value, Decimal) and not value.is_finite():
            raise ValueError(f"Invalid number in {key}")
        if isinstance(value, (str, Decimal, int)):
            result[key] = value
    return result


def extract_tables(ofx) -> dict[str, list[Row]]:
    names = {
        security.uniqueid: security.name
        for security in getattr(ofx, "security_list", None) or ()
    }
    tables = {}
    for account in ofx.accounts:
        account_fields = fields(account)
        for collection in ("transactions", "positions"):
            records = getattr(account.statement, collection, None)
            if records is None:
                continue
            rows = tables.setdefault(collection, [])
            for record in records:
                row = account_fields | fields(record)
                if "security" in row:
                    row["security"] = names.get(row["security"], row["security"])
                rows.append(row)
    return tables


def write_table(path: Path, rows: list[Row]) -> None:
    if path.suffix == ".csv" and not rows:
        print(f"  Skipping {path} (no rows)")
        return

    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
        ) as file:
            temporary = Path(file.name)
            if path.suffix == ".csv":
                columns = dict.fromkeys(key for row in rows for key in row)
                writer = csv.DictWriter(file, fieldnames=list(columns))
                writer.writeheader()
                writer.writerows(rows)
            else:
                simplejson.dump(rows, file, use_decimal=True)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print(f"  Saved {path}")


def find_inputs(patterns: list[str] | None) -> tuple[list[Path], bool]:
    if not patterns:
        sources = sorted(
            path
            for path in Path.cwd().iterdir()
            if path.suffix.lower() in {".ofx", ".qfx"} and path.is_file()
        )
        if not sources:
            print("No OFX or QFX files found", file=sys.stderr)
        return sources, not sources

    sources = []
    failed = False
    for pattern in patterns:
        path = Path(pattern)
        matches = (
            [path]
            if path.is_file()
            else sorted(match for match in map(Path, glob(pattern)) if match.is_file())
        )
        if not matches:
            print(f"No files matched {pattern}", file=sys.stderr)
            failed = True
        for match in matches:
            sources.append(match.parent.resolve() / match.name)
    return list(dict.fromkeys(sources)), failed


def plan_outputs(sources: list[Path], output_type: str):
    outputs = {}
    owners = defaultdict(list)
    for source in sources:
        outputs[source] = {
            "transactions": source.with_suffix(f".{output_type}"),
            "positions": source.with_suffix(f".positions.{output_type}"),
        }
        for path in (source, *outputs[source].values()):
            owners[path.with_name(path.name.casefold())].append(source)

    conflicts = set()
    for path, inputs in owners.items():
        if len(inputs) > 1:
            print(f"Conflicting output path: {path}", file=sys.stderr)
            conflicts.update(inputs)
    for source in conflicts:
        del outputs[source]
    return outputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o",
        "--outputtype",
        choices=("csv", "json"),
        default="csv",
        help="output format (default: csv)",
    )
    parser.add_argument(
        "-i",
        "--input",
        nargs="+",
        metavar="FILE",
        help="files or glob patterns (default: all OFX and QFX files here)",
    )
    args = parser.parse_args(argv)
    sources, failed = find_inputs(args.input)

    outputs = plan_outputs(sources, args.outputtype)
    for source, paths in outputs.items():
        try:
            print(f"Reading {source}...")
            tables = extract_tables(read_statement(source))
            for collection, rows in tables.items():
                write_table(paths[collection], rows)
        except (OSError, ValueError) as error:
            print(f"{source}: {error}", file=sys.stderr)
            failed = True

    return 1 if failed or len(outputs) != len(sources) else 0


if __name__ == "__main__":
    sys.exit(main())
