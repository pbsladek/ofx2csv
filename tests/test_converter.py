from decimal import Decimal
from pathlib import Path

import ofxkit
import pytest

from ofx2csv.converter import extract_tables, read_statement

FIXTURES = Path(__file__).parent / "fixtures"


def test_sgml_bank_statement() -> None:
    report = read_statement(FIXTURES / "bank.ofx")
    assert report.source.format == ofxkit.FileFormat.OFX
    tables = extract_tables(report)
    assert set(tables) == {"transactions"}
    (row,) = tables["transactions"]
    assert row["account_id"] == "00042"
    assert row["id"] == "00001"
    assert row["date"] == "12/04/2026"
    assert row["amount"] == Decimal("-8.50")


def test_qfx_investment_statement() -> None:
    report = read_statement(FIXTURES / "brokerage.qfx")
    assert report.source.format == ofxkit.FileFormat.QFX
    assert report.qfx.institution_id == "00001"
    tables = extract_tables(report)
    (trade,) = tables["transactions"]
    (position,) = tables["positions"]
    assert trade["security"] == position["security"] == "DEMO"
    assert trade["total"] == Decimal("-7.50")
    assert position["market_value"] == Decimal("8.50")
    assert position["date"] == "12/31/2026"
    assert "fees" not in trade


def test_account_listings_do_not_create_statement_rows() -> None:
    report = read_statement(FIXTURES / "bank.ofx")
    report.accounts.insert(0, ofxkit.InvestmentAccount(account_id="listing"))
    assert list(extract_tables(report)) == ["transactions"]


def test_missing_statement_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "empty.qfx"
    source.write_text("<OFX></OFX>")
    with pytest.raises(ValueError, match="No account statements"):
        read_statement(source)
