"""Convert OFX and QFX transactions and investment positions to CSV or JSON."""

import argparse
import sys
from collections import defaultdict
from glob import glob
from pathlib import Path

from . import __version__
from .converter import extract_tables, read_statement
from .writers import write_table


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


def plan_outputs(sources: list[Path], output_type: str) -> dict[Path, dict[str, Path]]:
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
    parser = argparse.ArgumentParser(prog="ofx2csv", description=__doc__)
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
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
                path = paths[collection]
                if write_table(path, rows):
                    print(f"  Saved {path}")
                else:
                    print(f"  Skipping {path} (no rows)")
        except (OSError, ValueError) as error:
            print(f"{source}: {error}", file=sys.stderr)
            failed = True

    return 1 if failed or len(outputs) != len(sources) else 0
