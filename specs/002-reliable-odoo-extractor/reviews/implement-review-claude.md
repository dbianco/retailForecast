# Implement review — claude — 2026-12-24

verdict: PASS

## Summary
I reviewed F2 on `nsandrin-clean` (a1d4a34..fae5d5a, 30 files changed, 9 of them in the fix commit fae5d5a). The three round-1 Codex findings and my own round-1 JSON-escape finding are fixed and each has a regression test, and the offline suite passes (`../work/f2-dev/Scripts/python.exe -m pytest -q --durations=5 --cov`: 192 passed, 100% statement coverage on `odoo/odoo_client.py` and `odoo/odoo_extract.py`). One warn remains: the new per-field sink masking no longer covers nested strings, and the contract still describes a whole-line mask.

Round-1 findings, rechecked against fae5d5a:
- Codex security (debug text in exceptions, T006): fixed. `odoo/odoo_client.py:117-126` now uses only a non-empty string `message` and otherwise returns "No error message provided". `tests/odoo/test_odoo_client.py:185-191 (`test_permanent_error_without_safe_message`)` covers raw text, a list, a debug-only dict and a non-string `message`. `tests/odoo/test_odoo_extract.py:579-588` checks that stderr does not contain the debug text.
- Codex correctness (default cap not checked against base, T030): fixed. `odoo/odoo_client.py:161-162` sends the default through the same validation. `tests/odoo/test_odoo_client.py:194-196 (`test_default_cap_respects_configured_base`)` expects `OdooConfigError` naming `ODOO_RETRY_MAX_SECONDS` for `retry_base_seconds=31`.
- Codex correctness (partial reads counted as 0, T042): fixed. `odoo/odoo_extract.py:250-253` counts each row as it arrives, and the upload, file write and watermark still run only after the iterator completes. The test at `tests/odoo/test_odoo_extract.py:579` checks `records == records_total == PAGE`, `upload == "not_attempted"`, no extract file and no state file.
- Codex test-coverage (test expected raw text, T006/T045): fixed. The old `test_permanent_non_dict_error_body` was replaced by the parametrised test above.
- Claude security (sink mask after JSON escaping): fixed for top-level fields. `odoo/odoo_extract.py:70-71` masks string values before `json.dumps`, and `tests/odoo/test_secrets.py:116-121` uses a secret containing `"`, `\` and a newline. See the warn below about nested values.
- Claude drift (implementation report header and T057 tick): fixed. `implementation-report.md:3` now says dc1debb was pushed on 2026-12-24, and `:11` says the `test` job passed on its first attempt. T057 is `[X]` in the committed `tasks.md`.

## Findings
- category: security
  severity: warn
  detail: `odoo/odoo_extract.py:70` (fae5d5a) masks only top-level string values. The old code masked the whole serialised line, and that line has been removed. Strings inside a nested dict or list are no longer masked at the sink, and `default=redact` handles only objects that JSON cannot serialise. I checked this offline. After `register_secret('fakekey123')`, a record with `fields={'nested': {'a': 'fakekey123'}, 'lst': ['Bearer abc']}` printed both values unmasked. Before fae5d5a both were masked. No event leaks today: the only nested field is `run_start.retry` (`odoo/odoo_extract.py:309-312`), which holds numbers, and the client already masks every `odoo_retry` field and exception message. Masking strings recursively, or keeping the whole-line `redact` as a final pass, would restore the second layer for nested values (T006 / research R7).
- category: drift
  severity: warn
  detail: `specs/002-reliable-odoo-extractor/contracts/odoo-client.md:62` says "The extractor's JSON formatter applies `redact` to each serialised line as a second layer". The `JsonLinesFormatter` docstring at `odoo/odoo_extract.py:55` says the same. Since fae5d5a the formatter masks each top-level string field before encoding, not the serialised line. Update both texts, or change the code to match them (see the finding above).
- category: drift
  severity: warn
  detail: In `specs/002-reliable-odoo-extractor/implementation-report.md`, the "Verification" section (`:23-24`) still gives the pre-fix counts: 186 passed in total and 157 in `tests/odoo`. The follow-up section at the end gives 192. Today's run has 163 tests in `tests/odoo`. The report contradicts itself. Mark the earlier figures as pre-fix.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
