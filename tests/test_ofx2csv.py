import csv
import json
import subprocess
from decimal import Decimal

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


def investment(trades=TRADE, positions=POSITION, securities=SECURITIES):
    return f"""<INVSTMTRS>
      <INVACCTFROM><BROKERID>example</BROKERID><ACCTID>004</ACCTID></INVACCTFROM>
      <INVTRANLIST>{trades}</INVTRANLIST>
      <INVPOSLIST>{positions}</INVPOSLIST>
    </INVSTMTRS>{securities}"""


def statement(path, body):
    path.write_text(f"<OFX>{body}</OFX>", encoding="utf-8")


def run_cli(directory, *args, expected=0):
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


def csv_rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def json_rows(path):
    return json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)


def test_default_converts_both_extensions_and_ignores_other_files(tmp_path):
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


def test_csv_includes_fields_from_later_accounts_and_positions(tmp_path):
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


def test_json_preserves_decimal_numbers_and_security_names(tmp_path):
    statement(tmp_path / "fund.qfx", investment())
    run_cli(tmp_path, "-o", "json")
    (trade,) = json_rows(tmp_path / "fund.json")
    assert trade["units"] == Decimal("1.000000000000000001")
    assert trade["total"] == Decimal("-10.00")
    (position,) = json_rows(tmp_path / "fund.positions.json")
    assert trade["security"] == position["security"] == "Example Fund"
    assert position["account_id"] == "004"


@pytest.mark.parametrize("securities", ["", SECURITIES.replace("ABC", "XYZ")])
def test_missing_security_uses_original_identifier(tmp_path, securities):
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
def test_empty_csv_table_does_not_block_other_table(tmp_path, body, output):
    statement(tmp_path / "fund.qfx", body)
    run_cli(tmp_path)
    assert list(tmp_path.glob("*.csv")) == [tmp_path / output]
    assert len(csv_rows(tmp_path / output)) == 1


def test_empty_csv_table_leaves_existing_file_intact(tmp_path):
    statement(tmp_path / "fund.qfx", investment(trades="", positions=""))
    previous = tmp_path / "fund.csv"
    previous.write_text("previous export")
    result = run_cli(tmp_path)
    assert previous.read_text() == "previous export"
    assert "fund.csv" in result.stdout
    assert not (tmp_path / "fund.positions.csv").exists()


def test_empty_json_tables_are_arrays(tmp_path):
    statement(tmp_path / "fund.qfx", investment(trades="", positions=""))
    run_cli(tmp_path, "-o", "json")
    assert json_rows(tmp_path / "fund.json") == []
    assert json_rows(tmp_path / "fund.positions.json") == []


def test_legacy_sgml_and_utf8_xml(tmp_path):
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


def test_overlapping_patterns_and_literal_brackets(tmp_path):
    statement(tmp_path / "fund[1].qfx", investment())
    statement(tmp_path / "other.ofx", BANK)
    result = run_cli(tmp_path, "-i", "fund[1].qfx", "*.qfx", "./*.qfx")
    assert result.stdout.count("Reading") == 1
    assert (tmp_path / "fund[1].csv").exists()
    assert not (tmp_path / "other.csv").exists()


@pytest.mark.parametrize(
    "bad", ["not a statement", "<OFX></OFX>", BANK.replace("-12.30", "NaN")]
)
def test_bad_input_does_not_overwrite_or_block_valid_input(tmp_path, bad):
    statement(tmp_path / "bad.ofx", bad)
    statement(tmp_path / "good.ofx", BANK)
    previous = tmp_path / "bad.json"
    previous.write_text("previous export")
    result = run_cli(tmp_path, "-o", "json", "-i", "bad.ofx", "good.ofx", expected=1)
    assert "bad.ofx" in result.stderr
    assert previous.read_text() == "previous export"
    assert json_rows(tmp_path / "good.json")[0]["id"] == "T1"


def test_unmatched_pattern_is_reported_but_valid_inputs_run(tmp_path):
    statement(tmp_path / "good.ofx", BANK)
    result = run_cli(tmp_path, "-i", "missing*.qfx", "good.ofx", expected=1)
    assert "missing*.qfx" in result.stderr
    assert (tmp_path / "good.csv").exists()


@pytest.mark.parametrize("name", ["same.qfx", "Same.qfx"])
def test_conflicting_output_names_are_reported_without_overwriting(tmp_path, name):
    statement(tmp_path / "same.ofx", BANK)
    statement(tmp_path / name, investment())
    statement(tmp_path / "unrelated.ofx", CARD)
    result = run_cli(tmp_path, expected=1)
    assert "same.csv" in result.stderr.lower()
    assert list(tmp_path.glob("*.csv")) == [tmp_path / "unrelated.csv"]


@pytest.mark.parametrize("encoding", ["USASCII", "NONE"])
def test_unspecified_legacy_charset(tmp_path, encoding):
    headers = f"OFXHEADER:100\r\nENCODING:{encoding}\r\nCHARSET:NONE\r\n\r\n"
    path = tmp_path / "legacy.qfx"
    path.write_bytes(f"{headers}<OFX>{BANK}</OFX>".encode("ascii"))
    run_cli(tmp_path)
    assert csv_rows(tmp_path / "legacy.csv")[0]["amount"] == "-12.30"


def test_no_files_and_invalid_output_type(tmp_path):
    assert run_cli(tmp_path, expected=1).stderr
    assert "invalid choice" in run_cli(tmp_path, "-o", "xml", expected=2).stderr


def test_malformed_statement_reports_error_and_continues(tmp_path):
    (tmp_path / "invalid.ofx").write_bytes(b"not an OFX file")
    statement(tmp_path / "missing-id.ofx", BANK.replace("<FITID>T1</FITID>", ""))
    statement(tmp_path / "valid.ofx", BANK)
    result = run_cli(tmp_path, expected=1)
    assert "invalid.ofx" in result.stderr
    assert "missing-id.ofx" in result.stderr
    assert list(tmp_path.glob("*.csv")) == [tmp_path / "valid.csv"]


def test_write_failure_leaves_no_temporary_file_and_continues(tmp_path):
    statement(tmp_path / "bad.ofx", BANK)
    (tmp_path / "bad.csv").mkdir()
    statement(tmp_path / "good.ofx", CARD)
    before = set(tmp_path.iterdir())
    result = run_cli(tmp_path, expected=1)
    assert "bad.csv" in result.stderr
    assert (tmp_path / "bad.csv").is_dir()
    assert set(tmp_path.iterdir()) - before == {tmp_path / "good.csv"}


def test_multiple_paths_to_same_input_are_processed_once(tmp_path):
    (tmp_path / "subdir").mkdir()
    (tmp_path / "directory.ofx").mkdir()
    statement(tmp_path / "bank.ofx", BANK)
    result = run_cli(tmp_path, "-i", "*.ofx", "subdir/../bank.ofx")
    assert result.stdout.count("Reading") == 1
    assert (tmp_path / "bank.csv").exists()


def test_brokerage_cash_transactions_include_zero_amounts(tmp_path):
    cash = BANK.split("<BANKTRANLIST>")[1].split("</BANKTRANLIST>")[0]
    cash = cash.replace("-12.30", "null")
    trades = TRADE + f"<INVBANKTRAN>{cash}</INVBANKTRAN>"
    statement(tmp_path / "fund.qfx", investment(trades=trades))
    run_cli(tmp_path)
    trade, deposit = csv_rows(tmp_path / "fund.csv")
    assert trade["type"] == "buystock"
    assert deposit["amount"] == "0"
    assert deposit["payee"] == "Corner Store"
