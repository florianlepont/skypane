# server/vendor - Vendor Provenance

## `qrcodegen.py`

- **Upstream:** QR Code generator library (Python), version 1.8.0, Project
  Nayuki, https://www.nayuki.io/page/qr-code-generator-library,
  https://github.com/nayuki/QR-Code-generator
- **Source:** the PyPI wheel `qrcodegen-1.8.0-py3-none-any.whl` (released
  2022-04-17), downloaded in an empty scratch directory on 2026-12-02 and
  unzipped there. The same file of the upstream repository at tag `v1.8.0`
  (`python/qrcodegen.py`) was compared byte for byte and is identical. The
  package is never installed, only this one file is vendored.
- **Licence:** MIT, Copyright (c) Project Nayuki. The permission notice is the
  header of the file itself.
- **Local modification:** one comment line, `# SPDX-License-Identifier: MIT`,
  added at the very top. No other byte differs.
- **Imports:** `collections`, `itertools`, `re`, `typing` and
  `collections.abc` only; no file, network, process or dynamic-code use.

| File | Bytes | SHA-256 |
|------|-------|---------|
| upstream `qrcodegen.py` | 39337 | `b089855caf16185c61421ea4927c1b213cf9468940d71fa8ab11ef83662dcc84` |
| `qrcodegen.py` as committed (SPDX line included) | 39368 | `dd010c29c895abf09ca00ed8ccdbbcef5bab41cef77b9d16e91cb58d4bae6e09` |

The committed file without its first line has the upstream hash.
`server/test_label_qr.py` checks both hashes and the import list.

## Exclusions

The file is third-party code kept byte for byte, so it is left out of the two
tools that would otherwise judge it as ours:

- coverage measurement: `*/server/vendor/*` in `[tool.coverage.run] omit`;
- lint: `server/vendor` in `[tool.ruff] extend-exclude` (ruff reports a
  stylistic finding in it).

The function-size, comment-history and SPDX gates scan it and pass without an
exclusion (its longest function is 61 lines).

## Upgrade

Fetch the new wheel in an empty scratch directory, compare it with the
upstream tag, read its imports again, add the SPDX line, and update the two
hashes here and in `server/test_label_qr.py`.
