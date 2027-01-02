# Based on whistler/ofx2csv.py, https://gist.github.com/whistler/e7c21c70d1cbb9c4b15d
# NKN: Modified to export transactions and positions separately.

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import ofxkit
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
