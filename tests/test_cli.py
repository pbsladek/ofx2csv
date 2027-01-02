import csv
import json
import subprocess
import sys
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path

import pytest

BANK = """<STMTRS>
  <CURDEF>USD</CURDEF>
  <BANKACCTFROM><BANKID>0001</BANKID><ACCTID>002</ACCTID><ACCTTYPE>CHECKING</ACCTTYPE></BANKACCTFROM>
  <BANKTRANLIST><STMTTRN>
    <TRNTYPE>DEBIT</TRNTYPE><DTPOSTED>20240302</DTPOSTED>
    <TRNAMT>-12.30</TRNAMT><FITID>T1</FITID><NAME>Corner Store</NAME>
  </STMTTRN></BANKTRANLIST>
</STMTRS>"""

CARD = """<CCSTMTRS>
  <CCACCTFROM><ACCTID>003</ACCTID></CCACCTFROM>
  <BANKTRANLIST><STMTTRN>
    <TRNTYPE>CREDIT</TRNTYPE><DTPOSTED>20240304</DTPOSTED><DTUSER>20240303</DTUSER>
    <TRNAMT>1.25</TRNAMT><FITID>T2</FITID><MEMO>Refund, item 2</MEMO>
  </STMTTRN></BANKTRANLIST>
</CCSTMTRS>"""

TRADE = """<BUYSTOCK><INVBUY>
  <INVTRAN><FITID>T3</FITID><DTTRADE>20240301</DTTRADE></INVTRAN>
  <SECID><UNIQUEID>ABC</UNIQUEID></SECID>
  <UNITS>1.000000000000000001</UNITS><UNITPRICE>10.00</UNITPRICE><TOTAL>-10.00</TOTAL>
</INVBUY></BUYSTOCK>"""

POSITION = """<POSSTOCK><INVPOS>
  <SECID><UNIQUEID>ABC</UNIQUEID></SECID>
  <UNITS>1</UNITS><UNITPRICE>12.30</UNITPRICE><MKTVAL>12.30</MKTVAL>
</INVPOS></POSSTOCK>"""

SECURITIES = """<SECLIST><STOCKINFO><SECINFO>
  <SECID><UNIQUEID>ABC</UNIQUEID></SECID><SECNAME>Example Fund</SECNAME>
</SECINFO></STOCKINFO></SECLIST>"""


def investment(
    trades: str = TRADE, positions: str = POSITION, securities: str = SECURITIES
) -> str:
    return f"""<INVSTMTRS>
      <INVACCTFROM><BROKERID>example</BROKERID><ACCTID>004</ACCTID></INVACCTFROM>
      <INVTRANLIST>{trades}</INVTRANLIST>
      <INVPOSLIST>{positions}</INVPOSLIST>
    </INVSTMTRS>{securities}"""


def statement(path: Path, body: str) -> None:
    path.write_text(f"<OFX>{body}</OFX>", encoding="utf-8")


def run_cli(
    directory: Path, *args: str, expected: int = 0
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["ofx2csv", *args],
        check=False,
        cwd=directory,
        capture_output=True,
        text=True,
    )
    assert result.returncode == expected, result.stdout + result.stderr
    assert "Traceback" not in result.stderr
    return result


def csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def json_rows(path: Path) -> list[dict[str, str | Decimal]]:
    rows: list[dict[str, str | Decimal]] = json.loads(
        path.read_text(encoding="utf-8"), parse_float=Decimal, parse_int=Decimal
    )
    return rows


def test_default_converts_both_extensions_and_ignores_other_files(
    tmp_path: Path,
) -> None:
    statement(tmp_path / "bank.OFX", BANK)
    statement(tmp_path / "card.qfx", CARD)
    statement(tmp_path / "other.txt", BANK)
    run_cli(tmp_path)
    assert {p.name for p in tmp_path.glob("*.csv")} == {"bank.csv", "card.csv"}
    (row,) = csv_rows(tmp_path / "bank.csv")
    assert row["account_id"] == row["number"] == "002"
    assert row["routing_number"] == "0001"
    assert row["amount"] == "-12.30"
    assert row["payee"] == "Corner Store"
    assert row["date"] == "03/02/2024"
    assert row["type"] == "debit"
    assert csv_rows(tmp_path / "card.csv")[0]["memo"] == "Refund, item 2"


def test_csv_includes_fields_from_later_accounts_and_positions(tmp_path: Path) -> None:
    dated = POSITION.replace(
        "</INVPOS>", "<DTPRICEASOF>20240305</DTPRICEASOF></INVPOS>"
    )
    body = BANK + CARD + investment(positions=POSITION + dated)
    statement(tmp_path / "mixed.qfx", body)
    run_cli(tmp_path)
    bank, card, trade = csv_rows(tmp_path / "mixed.csv")
    assert bank["user_date"] == ""
    assert card["user_date"] == "03/03/2024"
    assert card["account_id"] == "003"
    assert trade["brokerid"] == "example"
    assert trade["security"] == "Example Fund"
    assert trade["tradeDate"] == "03/01/2024"
    assert trade["units"] == "1.000000000000000001"
    first, second = csv_rows(tmp_path / "mixed.positions.csv")
    assert first["date"] == ""
    assert second["date"] == "03/05/2024"
    assert second["market_value"] == "12.30"


def test_json_preserves_decimal_numbers_and_security_names(tmp_path: Path) -> None:
    statement(tmp_path / "fund.qfx", investment())
    run_cli(tmp_path, "-o", "json")
    (trade,) = json_rows(tmp_path / "fund.json")
    assert trade["units"] == Decimal("1.000000000000000001")
    assert trade["total"] == Decimal("-10.00")
    (position,) = json_rows(tmp_path / "fund.positions.json")
    assert trade["security"] == position["security"] == "Example Fund"
    assert position["account_id"] == "004"


@pytest.mark.parametrize("securities", ["", SECURITIES.replace("ABC", "XYZ")])
def test_missing_security_uses_original_identifier(
    tmp_path: Path, securities: str
) -> None:
    statement(tmp_path / "fund.qfx", investment(securities=securities))
    run_cli(tmp_path)
    for name in ("fund.csv", "fund.positions.csv"):
        assert csv_rows(tmp_path / name)[0]["security"] == "ABC"


@pytest.mark.parametrize(
    "body, output",
    [
        (investment(trades=""), "fund.positions.csv"),
        (investment(positions=""), "fund.csv"),
    ],
)
def test_empty_csv_table_does_not_block_other_table(
    tmp_path: Path, body: str, output: str
) -> None:
    statement(tmp_path / "fund.qfx", body)
    run_cli(tmp_path)
    assert list(tmp_path.glob("*.csv")) == [tmp_path / output]
    assert len(csv_rows(tmp_path / output)) == 1


def test_empty_csv_table_leaves_existing_file_intact(tmp_path: Path) -> None:
    statement(tmp_path / "fund.qfx", investment(trades="", positions=""))
    previous = tmp_path / "fund.csv"
    previous.write_text("previous export")
    result = run_cli(tmp_path)
    assert previous.read_text() == "previous export"
    assert "fund.csv" in result.stdout
    assert not (tmp_path / "fund.positions.csv").exists()


def test_empty_json_tables_are_arrays(tmp_path: Path) -> None:
    statement(tmp_path / "fund.qfx", investment(trades="", positions=""))
    run_cli(tmp_path, "-o", "json")
    assert json_rows(tmp_path / "fund.json") == []
    assert json_rows(tmp_path / "fund.positions.json") == []


def test_legacy_sgml_and_utf8_xml(tmp_path: Path) -> None:
    sgml = """OFXHEADER:100
DATA:OFXSGML
VERSION:102
ENCODING:USASCII
CHARSET:1252

<OFX><STMTRS><BANKTRANLIST><STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>20240302
<TRNAMT>-5.00
<FITID>1
<NAME>Café
</STMTTRN></BANKTRANLIST></STMTRS></OFX>"""
    (tmp_path / "old.ofx").write_bytes(sgml.encode("cp1252"))
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<OFX>' + BANK + "</OFX>"
    (tmp_path / "new.ofx").write_bytes(
        xml.replace("Corner Store", "Café").encode("utf-8-sig")
    )
    run_cli(tmp_path, "-i", "*.ofx", "-o", "json")
    for stem in ("old", "new"):
        assert json_rows(tmp_path / f"{stem}.json")[0]["payee"] == "Café"
        assert not (tmp_path / f"{stem}.positions.json").exists()


def test_overlapping_patterns_and_literal_brackets(tmp_path: Path) -> None:
    statement(tmp_path / "fund[1].qfx", investment())
    statement(tmp_path / "other.ofx", BANK)
    result = run_cli(tmp_path, "-i", "fund[1].qfx", "*.qfx", "./*.qfx")
    assert result.stdout.count("Reading") == 1
    assert (tmp_path / "fund[1].csv").exists()
    assert not (tmp_path / "other.csv").exists()


@pytest.mark.parametrize(
    "bad", ["not a statement", "<OFX></OFX>", BANK.replace("-12.30", "NaN")]
)
def test_bad_input_does_not_overwrite_or_block_valid_input(
    tmp_path: Path, bad: str
) -> None:
    statement(tmp_path / "bad.ofx", bad)
    statement(tmp_path / "good.ofx", BANK)
    previous = tmp_path / "bad.json"
    previous.write_text("previous export")
    result = run_cli(tmp_path, "-o", "json", "-i", "bad.ofx", "good.ofx", expected=1)
    assert "bad.ofx" in result.stderr
    assert previous.read_text() == "previous export"
    assert json_rows(tmp_path / "good.json")[0]["id"] == "T1"


def test_unmatched_pattern_is_reported_but_valid_inputs_run(tmp_path: Path) -> None:
    statement(tmp_path / "good.ofx", BANK)
    result = run_cli(tmp_path, "-i", "missing*.qfx", "good.ofx", expected=1)
    assert "missing*.qfx" in result.stderr
    assert (tmp_path / "good.csv").exists()


@pytest.mark.parametrize("name", ["same.qfx", "Same.qfx"])
def test_conflicting_output_names_are_reported_without_overwriting(
    tmp_path: Path, name: str
) -> None:
    statement(tmp_path / "same.ofx", BANK)
    statement(tmp_path / name, investment())
    statement(tmp_path / "unrelated.ofx", CARD)
    result = run_cli(tmp_path, expected=1)
    assert "same.csv" in result.stderr.lower()
    assert list(tmp_path.glob("*.csv")) == [tmp_path / "unrelated.csv"]


@pytest.mark.parametrize("encoding", ["USASCII", "NONE"])
def test_unspecified_legacy_charset(tmp_path: Path, encoding: str) -> None:
    headers = f"OFXHEADER:100\r\nENCODING:{encoding}\r\nCHARSET:NONE\r\n\r\n"
    path = tmp_path / "legacy.qfx"
    path.write_bytes(f"{headers}<OFX>{BANK}</OFX>".encode("ascii"))
    run_cli(tmp_path)
    assert csv_rows(tmp_path / "legacy.csv")[0]["amount"] == "-12.30"


def test_no_files_and_invalid_output_type(tmp_path: Path) -> None:
    assert run_cli(tmp_path, expected=1).stderr
    assert "invalid choice" in run_cli(tmp_path, "-o", "xml", expected=2).stderr


def test_malformed_statement_reports_error_and_continues(tmp_path: Path) -> None:
    (tmp_path / "invalid.ofx").write_bytes(b"not an OFX file")
    statement(tmp_path / "missing-id.ofx", BANK.replace("<FITID>T1</FITID>", ""))
    statement(tmp_path / "valid.ofx", BANK)
    result = run_cli(tmp_path, expected=1)
    assert "invalid.ofx" in result.stderr
    assert "missing-id.ofx" in result.stderr
    assert list(tmp_path.glob("*.csv")) == [tmp_path / "valid.csv"]


def test_write_failure_leaves_no_temporary_file_and_continues(tmp_path: Path) -> None:
    statement(tmp_path / "bad.ofx", BANK)
    (tmp_path / "bad.csv").mkdir()
    statement(tmp_path / "good.ofx", CARD)
    before = set(tmp_path.iterdir())
    result = run_cli(tmp_path, expected=1)
    assert "bad.csv" in result.stderr
    assert (tmp_path / "bad.csv").is_dir()
    assert set(tmp_path.iterdir()) - before == {tmp_path / "good.csv"}


def test_multiple_paths_to_same_input_are_processed_once(tmp_path: Path) -> None:
    (tmp_path / "subdir").mkdir()
    (tmp_path / "directory.ofx").mkdir()
    statement(tmp_path / "bank.ofx", BANK)
    result = run_cli(tmp_path, "-i", "*.ofx", "subdir/../bank.ofx")
    assert result.stdout.count("Reading") == 1
    assert (tmp_path / "bank.csv").exists()


def test_brokerage_cash_transactions_include_zero_amounts(tmp_path: Path) -> None:
    cash = BANK.split("<BANKTRANLIST>")[1].split("</BANKTRANLIST>")[0]
    cash = cash.replace("-12.30", "0.00")
    trades = TRADE + f"<INVBANKTRAN>{cash}</INVBANKTRAN>"
    statement(tmp_path / "fund.qfx", investment(trades=trades))
    run_cli(tmp_path)
    trade, deposit = csv_rows(tmp_path / "fund.csv")
    assert trade["type"] == "buystock"
    assert deposit["amount"] == "0.00"
    assert deposit["payee"] == "Corner Store"


def test_qfx_preserves_local_date_and_legacy_bank_columns(tmp_path: Path) -> None:
    signon = """<SIGNONMSGSRSV1><SONRS><STATUS><CODE>0</CODE></STATUS>
      <INTU.BID>00010</INTU.BID><INTU.USERID>example-user</INTU.USERID>
    </SONRS></SIGNONMSGSRSV1>"""
    bank = BANK.replace("20240302", "20240302233000[-5:EST]").replace(
        "<FITID>T1</FITID>", "<FITID>0004</FITID><CHECKNUM>007</CHECKNUM>"
    )
    statement(tmp_path / "bank.QFX", signon + bank)
    run_cli(tmp_path, "-o", "json")
    (row,) = json_rows(tmp_path / "bank.json")
    assert row == {
        "account_id": "002",
        "number": "002",
        "account_type": "CHECKING",
        "branch_id": "",
        "routing_number": "0001",
        "curdef": "USD",
        "date": "03/02/2024",
        "amount": Decimal("-12.30"),
        "id": "0004",
        "checknum": "007",
        "mcc": "",
        "memo": "",
        "payee": "Corner Store",
        "type": "debit",
    }


def test_brokerage_keeps_source_order_and_investment_columns(tmp_path: Path) -> None:
    cash = BANK.split("<BANKTRANLIST>")[1].split("</BANKTRANLIST>")[0]
    trade = TRADE.replace("</INVTRAN>", "<DTSETTLE>20240305</DTSETTLE></INVTRAN>")
    trade = trade.replace(
        "</INVBUY>",
        "<COMMISSION>0.00</COMMISSION><FEES>0.15</FEES><INV401KSOURCE>PRETAX</INV401KSOURCE></INVBUY>",
    )
    statement(
        tmp_path / "fund.ofx",
        investment(trades=f"<INVBANKTRAN>{cash}</INVBANKTRAN>{trade}"),
    )
    run_cli(tmp_path)
    debit, purchase = csv_rows(tmp_path / "fund.csv")
    assert [debit["id"], purchase["id"]] == ["T1", "T3"]
    assert debit["brokerid"] == purchase["brokerid"] == "example"
    assert purchase["commission"] == "0.00"
    assert purchase["fees"] == "0.15"
    assert purchase["settleDate"] == "03/05/2024"
    assert purchase["inv401ksource"] == "PRETAX"


def test_security_names_match_identifier_and_type(tmp_path: Path) -> None:
    def typed(xml: str, kind: str) -> str:
        return xml.replace("</SECID>", f"<UNIQUEIDTYPE>{kind}</UNIQUEIDTYPE></SECID>")

    securities = typed(SECURITIES, "CUSIP")
    other = typed(SECURITIES, "ISIN").replace("Example Fund", "Other Fund")
    securities = securities.replace("</SECLIST>", other.removeprefix("<SECLIST>"))
    body = investment(typed(TRADE, "CUSIP"), typed(POSITION, "ISIN"), securities)
    statement(tmp_path / "typed.qfx", body)
    run_cli(tmp_path)
    assert csv_rows(tmp_path / "typed.csv")[0]["security"] == "Example Fund"
    assert csv_rows(tmp_path / "typed.positions.csv")[0]["security"] == "Other Fund"


@pytest.mark.parametrize("amount", ["null", "-null"])
def test_null_amount_rejects_statement_and_continues_batch(
    tmp_path: Path, amount: str
) -> None:
    source = tmp_path / "bad.ofx"
    statement(source, BANK.replace("-12.30", amount))
    original = source.read_bytes()
    previous = tmp_path / "bad.json"
    previous.write_text("previous export")
    bank = BANK.replace("-12.30", "0").replace(
        "</STMTTRN>", "<MEMO>null</MEMO></STMTTRN>"
    )
    statement(tmp_path / "good.ofx", bank)
    result = run_cli(tmp_path, "-o", "json", expected=1)
    assert "bad.ofx" in result.stderr
    assert "invalid transaction amount" in result.stderr.lower()
    assert source.read_bytes() == original
    assert previous.read_text() == "previous export"
    (row,) = json_rows(tmp_path / "good.json")
    assert row["amount"] == 0
    assert row["memo"] == "null"


def test_null_brokerage_cash_amount_blocks_both_exports(tmp_path: Path) -> None:
    cash = BANK.split("<BANKTRANLIST>")[1].split("</BANKTRANLIST>")[0]
    cash = cash.replace("-12.30", "null")
    trades = TRADE + f"<INVBANKTRAN>{cash}</INVBANKTRAN>"
    statement(tmp_path / "fund.qfx", investment(trades=trades))
    result = run_cli(tmp_path, expected=1)
    assert "fund.qfx" in result.stderr
    assert not list(tmp_path.glob("*.csv"))


def test_missing_investment_values_are_distinct_from_zero(tmp_path: Path) -> None:
    zero_fee = TRADE.replace("T3", "T4").replace(
        "</INVBUY>", "<FEES>0.00</FEES></INVBUY>"
    )
    unpriced_position = POSITION.replace("<UNITPRICE>12.30</UNITPRICE>", "")
    statement(
        tmp_path / "fund.qfx",
        investment(TRADE + zero_fee, unpriced_position + POSITION),
    )
    run_cli(tmp_path)
    first, second = csv_rows(tmp_path / "fund.csv")
    assert first["fees"] == ""
    assert second["fees"] == "0.00"
    assert csv_rows(tmp_path / "fund.positions.csv")[0]["unit_price"] == ""
    run_cli(tmp_path, "-o", "json")
    missing, zero = json_rows(tmp_path / "fund.json")
    assert "fees" not in missing
    assert zero["fees"] == 0
    assert "unit_price" not in json_rows(tmp_path / "fund.positions.json")[0]


def test_invalid_transaction_amount_is_not_logged(tmp_path: Path) -> None:
    statement(tmp_path / "bad.ofx", BANK + CARD.replace("1.25", "bad-amount"))
    result = run_cli(tmp_path, expected=1)
    assert "bad-amount" not in result.stderr
    assert not (tmp_path / "bad.csv").exists()


def test_duplicate_ids_are_reported_only_within_the_same_account(
    tmp_path: Path,
) -> None:
    statement(tmp_path / "shared.ofx", BANK + CARD.replace("T2", "T1"))
    statement(tmp_path / "duplicate.ofx", BANK + BANK)
    result = run_cli(tmp_path)
    assert "duplicate.ofx" in result.stderr
    assert "shared.ofx" not in result.stderr
    assert len(csv_rows(tmp_path / "duplicate.csv")) == 2
    assert len(csv_rows(tmp_path / "shared.csv")) == 2


def test_pending_transactions_remain_separate_from_posted_rows(tmp_path: Path) -> None:
    pending = """<BANKTRANLISTP><DTASOF>20240304</DTASOF><STMTTRNP>
      <TRNTYPE>DEBIT</TRNTYPE><DTTRAN>20240303</DTTRAN>
      <TRNAMT>-4.99</TRNAMT><NAME>Pending purchase</NAME>
    </STMTTRNP></BANKTRANLISTP>"""
    statement(tmp_path / "bank.ofx", BANK.replace("</STMTRS>", pending + "</STMTRS>"))
    run_cli(tmp_path, "-o", "json")
    (posted,) = json_rows(tmp_path / "bank.json")
    assert posted["id"] == "T1"
    assert posted["amount"] == Decimal("-12.30")


def test_version_matches_installed_metadata(tmp_path: Path) -> None:
    command = run_cli(tmp_path, "--version")
    module = subprocess.run(
        [sys.executable, "-m", "ofx2csv", "--version"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert command.stdout == module.stdout == f"ofx2csv {version('ofx2csv')}\n"
    assert command.stderr == module.stderr == ""
    assert not list(tmp_path.iterdir())
