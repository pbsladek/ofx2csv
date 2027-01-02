#!/usr/bin/env -S uv run
"""Convert OFX and QFX transactions and investment positions to CSV or JSON."""

# Based on whistler/ofx2csv.py, https://gist.github.com/whistler/e7c21c70d1cbb9c4b15d
# NKN: Modified to export transactions and positions separately.

import argparse
import csv
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal
from glob import glob
from pathlib import Path
from tempfile import NamedTemporaryFile

import ofxkit
import simplejson
from ofxkit.models import Account, Position, SecurityId

type Row = dict[str, str | Decimal]


def read_statement(path: Path) -> ofxkit.Report:
    file_format = (
        ofxkit.FileFormat.QFX
        if path.suffix.lower() == ".qfx"
        else ofxkit.FileFormat.OFX
    )
    report = ofxkit.load(path, format=file_format, mode="compatible")

    if not any(account.statement is not None for account in report.accounts):
        raise ValueError("No account statements found")
    if any(issue.code == "DUPLICATE_FITID" for issue in report.diagnostics):
        print(
            f"{path}: duplicate transaction IDs, retaining all entries", file=sys.stderr
        )
    return report


def fields(**values: str | date | Decimal | None) -> Row:
    return {
        key: value.strftime("%m/%d/%Y") if isinstance(value, date) else value
        for key, value in values.items()
        if value is not None
    }


def account_fields(account: Account) -> Row:
    identity = account.identity
    return fields(
        account_id=account.account_id or "",
        account_type=identity.account_type or "",
        branch_id=identity.branch_id or "",
        brokerid=identity.broker_id,
        curdef=account.statement.currency if account.statement else None,
        desc=account.description,
        number=account.account_id or "",
        routing_number=identity.routing_number or "",
    )


def entry_fields(
    entry: ofxkit.BankTransaction | ofxkit.InvestmentTransaction | Position,
    names: dict[SecurityId, str],
) -> Row:
    if isinstance(entry, ofxkit.BankTransaction):
        return fields(
            amount=entry.amount,
            checknum=entry.check_number or "",
            date=entry.posted_date,
            id=entry.fitid,
            mcc=entry.merchant_category or "",
            memo=entry.memo or "",
            payee=entry.payee or "",
            sic=entry.sic,
            type=entry.type or "",
            user_date=entry.user_date,
        )

    identifier = entry.security_id
    security = names.get(identifier, identifier.value) if identifier else ""
    if isinstance(entry, Position):
        return fields(
            date=entry.price_date,
            market_value=entry.market_value,
            security=security,
            unit_price=entry.unit_price,
            units=entry.units,
        )

    return fields(
        commission=entry.commission,
        fees=entry.fees,
        id=entry.fitid,
        income_type=entry.income_type or "",
        inv401ksource=entry.source_401k,
        memo=entry.memo or "",
        security=security,
        settleDate=entry.settlement_date,
        tferaction=entry.transfer_action,
        total=entry.total,
        tradeDate=entry.trade_date,
        type=entry.type,
        unit_price=entry.unit_price,
        units=entry.units,
    )


def extract_tables(report: ofxkit.Report) -> dict[str, list[Row]]:
    names = {
        security.id: security.name for security in report.securities if security.name
    }
    tables: dict[str, list[Row]] = {"transactions": []}
    for account in report.accounts:
        statement = account.statement
        if statement is None:
            continue
        metadata = account_fields(account)
        tables["transactions"].extend(
            metadata | entry_fields(entry, names) for entry in statement.transactions
        )
        if isinstance(statement, ofxkit.InvestmentStatement):
            tables.setdefault("positions", []).extend(
                metadata | entry_fields(position, names)
                for position in statement.positions
            )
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
