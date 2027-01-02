import csv
import json
from decimal import Decimal
from pathlib import Path

import pytest

from ofx2csv.writers import write_table


def test_csv_quotes_text_and_keeps_first_seen_column_order(tmp_path: Path) -> None:
    output = tmp_path / "account.csv"
    memo = 'Café, "sample"\nline two'
    assert write_table(
        output, [{"memo": memo}, {"id": "001", "amount": Decimal("0.00")}]
    )
    with output.open(encoding="utf-8", newline="") as stream:
        assert list(csv.reader(stream)) == [
            ["memo", "id", "amount"],
            [memo, "", ""],
            ["", "001", "0.00"],
        ]


def test_json_replaces_previous_export_and_preserves_precision(tmp_path: Path) -> None:
    output = tmp_path / "account.json"
    output.write_text("old data")
    value = Decimal("9876543210.01234567890123456789")
    assert write_table(output, [{"units": value}])
    assert json.loads(output.read_text(), parse_float=Decimal) == [{"units": value}]


def test_csv_encoding_error_preserves_existing_file(tmp_path: Path) -> None:
    output = tmp_path / "account.csv"
    output.write_text("previous")
    with pytest.raises(UnicodeEncodeError):
        write_table(output, [{"memo": "\ud800"}])
    assert output.read_text() == "previous"
    assert list(tmp_path.iterdir()) == [output]


def test_missing_output_directory_reports_the_original_error(tmp_path: Path) -> None:
    output = tmp_path / "missing" / "account.json"
    with pytest.raises(FileNotFoundError):
        write_table(output, [])
    assert not output.parent.exists()
