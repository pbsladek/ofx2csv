# Changelog

## Unreleased

- Added `ofx2csv --version` and `python -m ofx2csv`. Use `uv run ofx2csv`
  from a checkout.
- Added CSV and JSON exports for OFX and QFX bank, credit card and investment
  statements. Each input gets a transaction file and, for investment accounts,
  a separate positions file.
- Switched to ofxkit 0.1.0. Posted transactions with missing or invalid amounts
  now fail the file. Missing optional investment values stay blank in CSV and
  are omitted from JSON.
- Added automated tests for Python 3.14 and 3.15, distribution checks and an
  MIT license.
