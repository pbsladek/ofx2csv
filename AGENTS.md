# Working on ofx2csv

Use Python 3.14 or later and uv. Check `git status --short --branch` before
editing. Preserve unrelated changes. Read the README and relevant tests first.

## Code and data

- Keep argument parsing, path selection and exit codes in `src/ofx2csv/cli.py`.
  Use the public ofxkit API in `converter.py`. Keep file serialization and
  atomic replacement in `writers.py`.
- Preserve decimal precision, IDs with leading zeros, statement dates, account
  boundaries and transaction order. Keep pending transactions separate from
  posted entries. A missing amount must never become an invented zero.
- Use invented financial data only. Keep statements, exports, credentials and
  raw financial data out of logs and commits. Review new synthetic fixtures
  individually before adding a narrow exception to `.gitignore`.
- For CLI changes, exercise the installed `ofx2csv` command using a temporary
  directory for input and output. Cover successful conversions, failures
  and the effect on existing files.
- Update the README and the Unreleased section of CHANGELOG.md for visible
  changes. Update `uv.lock` when changing dependency requirements.

## Verification

Run the closest tests first with `uv run --locked pytest` and the relevant
test path. Run `make check` and `git diff --check` before handing off.
For packaging or release changes, run `make build` and `make test-wheel`.
CI uses Python 3.14 and 3.15. Keep private data and test fixtures out of
the wheel and source distribution.
