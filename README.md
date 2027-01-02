# ofx2csv

Convert OFX and QFX bank, credit card, and investment statements to CSV or JSON.
Each input file gets its own export, with posted transactions and trades from
all accounts combined and investment positions in a separate file. Pending
transactions are excluded.

## Run with uv

ofx2csv requires Python 3.14 or later. Install
[uv](https://docs.astral.sh/uv/getting-started/installation/) and run these
commands from the project directory. By default, uv uses Python 3.14, creates
the virtual environment, and installs the locked dependencies.

```sh
uv sync --locked
uv run ofx2csv
```

By default, the converter looks for `.ofx` and `.qfx` files in the current
directory, regardless of extension case. Use `-i` or `--input` for specific
paths or patterns. Quote patterns so the converter can expand them. Overlapping
patterns process a file only once.

```sh
uv run ofx2csv -i checking.ofx brokerage.qfx
uv run ofx2csv -i 'statements/2024-*.qfx' card.ofx
uv run ofx2csv -o json -i brokerage.qfx
uv run ofx2csv --help
```

## Reading statements

The converter uses [ofxkit 0.1.0](https://pypi.org/project/ofxkit/0.1.0/) in
compatible mode for legacy SGML and XML downloads. Files with a `.qfx`
extension use the QFX reader. If an entry cannot be parsed, the converter
reports the error and skips the whole file.

Posted transactions require a numeric amount. A missing amount, `null`, or
`-null` causes the converter to reject the statement, leave existing exports
untouched, and continue with the next file. A reported zero is valid.
The converter warns about repeated transaction IDs within an account and
keeps all rows. The original statement is never edited.

## Output

Exports are written beside each input. For `brokerage.qfx`, the output names are

| Format | Transactions | Investment positions |
| --- | --- | --- |
| CSV (default) | `brokerage.csv` | `brokerage.positions.csv` |
| `-o json` | `brokerage.json` | `brokerage.positions.json` |

- CSV includes every column found across the rows. Missing values are blank.
  Empty tables are skipped, leaving any previous CSV in place.
- JSON contains an array of objects per file. Empty tables produce `[]`.
  Bank and credit card statements have no positions table in either format.
- Dates use `MM/DD/YYYY` and keep the calendar date in the statement's time
  zone. Decimal values retain their precision in CSV and are written as
  numbers in JSON. Missing optional investment values leave CSV cells blank
  and are omitted from JSON. A CSV column appears only if at least one row
  supplies a value.
- Securities use their names when the identifier and its type match a named
  security in the statement. Otherwise the export keeps the original ID.
- A successful write replaces any previous file at that path. Each input
  reserves both output names. The converter checks names without regard to
  case, so rename one of `Checking.ofx` and `checking.qfx` before converting
  them together.

The converter reports unmatched patterns, conflicting names, unreadable or
invalid statements, and write errors on standard error. Other inputs still run.
The exit status is 0 for success, 1 for a conversion or input error, and 2 for
invalid command-line arguments.

## Development

```sh
uv lock --check
uv run --locked pytest
```

The tests run the CLI with synthetic statements in temporary directories.
