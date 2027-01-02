# Reporting a vulnerability

If GitHub offers **Report a vulnerability** on the
[Security tab](https://github.com/pbsladek/ofx2csv/security), use it to
contact the maintainer privately. Otherwise, open an
[issue](https://github.com/pbsladek/ofx2csv/issues/new) titled
“Request for a private security contact” and leave out the details until
the maintainer provides a private channel.

In the private report, include the output of `ofx2csv --version`, your
Python version and operating system, the expected and observed behavior,
and steps to reproduce with invented data. Use a minimal synthetic statement.

## Protecting statement data

- Keep real statements and exports outside the checkout. CSV and JSON files
  can contain account numbers, balances, merchant names and transaction IDs.
- Review filenames and paths before sharing logs. Never attach a real bank
  download, credentials, access tokens, screenshots or an export to a report.
- Successful conversions replace existing exports with the same names.
  Run unfamiliar samples in a separate directory.
- If private data is published by accident, remove public access as soon as
  possible and contact the maintainer privately. Revoke any exposed credentials.
