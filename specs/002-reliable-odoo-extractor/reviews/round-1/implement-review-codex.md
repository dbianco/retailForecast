# Implement review — codex — 2026-12-24

verdict: ISSUES

## Summary
The 28-file F2 diff on nsandrin-clean (a1d4a34..dc1debb) and local T057 edits record an 11-second CI test step within the 60-second limit, and all 186 offline tests passed with 100% statement coverage, but mocked checks reproduced debug disclosure, invalid retry settings and incorrect partial-read counts.

## Findings
- category: security
  severity: blocking
  detail: T006 requires only the Odoo message field. At odoo/odoo_client.py:121-124 the fallback copies raw response text into exceptions. A mocked 400 containing only {"debug":"private trace"} exposed that trace in OdooRequestError, which odoo/odoo_extract.py:273 and :329 copy to stderr. Use a generic fallback when a string message is absent.
- category: correctness
  severity: blocking
  detail: T030 requires max_seconds >= base_seconds before any request. At odoo/odoo_client.py:159-160 a default bypasses validation. With retry_base_seconds=31 and no maximum override, the client accepted a cap of 30 at odoo/odoo_client.py:207-208. Validate the resolved default against the effective base and raise OdooConfigError.
- category: correctness
  severity: warn
  detail: T042 and contracts/log-events.md define records as rows read. At odoo/odoo_extract.py:249-250 the count updates only after the iterator completes. A mocked first page of 500 rows followed by a second-page failure reported zero in model_result and therefore contributes zero to records_total at line 324. Count rows as they arrive while keeping uploads conditional on complete extraction.
- category: test-coverage
  severity: warn
  detail: T006 and T045 require excluding debug data. tests/odoo/test_odoo_client.py:186-187 explicitly requires raw text in the exception, and tests/odoo/test_secrets.py:17-19 supplies debug only alongside a message. Replace the raw-text expectation and check a debug-only 400 response in both exception and stderr assertions.

## Checklist
- Tasks completed match tasks.md ticks: FAIL
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: FAIL
- Blocking tasks have corresponding tests: FAIL
