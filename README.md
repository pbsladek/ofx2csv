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
uv run ofx2csv --version
uv run ofx2csv --help
```

Keep real statements outside the checkout. A successful conversion replaces
any existing export with the same name. See [SECURITY.md](SECURITY.md) for
how to report a problem using synthetic data.

By default, the converter looks for `.ofx` and `.qfx` files in the current
directory, regardless of extension case. Use `-i` or `--input` for specific
paths or patterns. Quote patterns so the converter can expand them. Overlapping
patterns process a file only once.

```sh
uv run ofx2csv
uv run ofx2csv -i ../statements/checking.ofx ../statements/brokerage.qfx
uv run ofx2csv -i '../statements/2024-*.qfx'
uv run ofx2csv -o json -i ../statements/brokerage.qfx
```

To try it with invented data, run these commands from the checkout.
They create a temporary directory containing the sample and its CSV export.

```sh
sample_dir=$(mktemp -d)
cp tests/fixtures/bank.ofx "$sample_dir/"
uv run ofx2csv -i "$sample_dir/bank.ofx"
cat "$sample_dir/bank.csv"
```

The CSV should have one debit for `-8.50` from Example Cafe.
You can also run the CLI with `uv run python -m ofx2csv`.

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

Run `uv sync --locked` after cloning. Use the following Make targets from
the project directory on macOS or Linux.

| Command | What it does |
| --- | --- |
| `make sync` | Install the locked project and development tools. |
| `make test` | Run pytest with warnings treated as errors. |
| `make lint` | Run Ruff lint and formatting checks. |
| `make format` | Apply Ruff formatting. |
| `make typecheck` | Run strict mypy checks. |
| `make coverage` | Measure statement and branch coverage, including CLI subprocesses. |
| `make check` | Run lint, type checking and tests with a 95% combined coverage minimum. |
| `make build` | Build and verify the wheel and source archive in `dist/`. |
| `make test-wheel` | Test the built wheel in a separate environment with locked dependencies. |

CI tests Python 3.14 and 3.15 on pushes and pull requests. Use
`uv run --locked pytest tests/test_cli.py` for a focused run. See
[AGENTS.md](AGENTS.md) for code organization and fixture guidance.

## Releases

Update the version in `pyproject.toml`, run `uv lock`, and move the relevant
[Unreleased notes](CHANGELOG.md) into a dated section for the version.
Start with an empty `dist/` directory. Run `make check`, `make build` and
`make test-wheel` before merging the release changes into `main`.

Pushing a tag such as `v0.1.0` starts the [release workflow](.github/workflows/release.yml).
The tag must match the package version and point to a commit on `main`.
The workflow runs CI and attaches the tested wheel and source archive to a
GitHub release.

PyPI publication is disabled by default. To opt in, configure a GitHub
environment named `pypi` and a [PyPI Trusted Publisher](https://docs.pypi.org/trusted-publishers/adding-a-publisher/)
for owner `pbsladek`, repository `ofx2csv`, workflow `release.yml` and
environment `pypi`. Set the GitHub repository variable `PUBLISH_TO_PYPI` to
`true` before pushing the tag. The PyPI job uses the same tested artifacts.

## License

ofx2csv is licensed under the [MIT License](LICENSE).
