# Implement review — claude — 2026-12-24

verdict: PASS

## Summary
I reviewed F2 on `nsandrin-clean` (a1d4a34..dc1debb, 28 files changed, plus uncommitted edits to tasks.md and implementation-report.md for T057). The client retry state machine, the watermark and atomic-save loop, the JSON-lines logging and the redaction match tasks T001–T058 and the three contracts. The offline suite passes locally (`../work/f2-dev/Scripts/python.exe -m pytest -q --durations=5 --cov`: 186 passed, 100% coverage on `odoo/odoo_client.py` and `odoo/odoo_extract.py`). The three warn-level findings below are about the report's wording and one defence-in-depth gap. None blocks.

## Findings
- category: drift
  severity: warn
  detail: `specs/002-reliable-odoo-extractor/implementation-report.md:3` still says the work was done with "no commit, push, branch or deployment" and is dated 2026-12-23. The uncommitted edit to the T057 row (`implementation-report.md:11`) now cites a CI run on dc1debb, which means dc1debb was committed and pushed. The header contradicts the T057 evidence. Update the header (or add a dated note) when the T057 edits are committed.
- category: drift
  severity: warn
  detail: The T057 tick exists only in the working tree. Committed dc1debb `tasks.md:229` still shows `[ ]` for T057. The `[X]` and the CI evidence (`implementation-report.md:11`, `:18`) are uncommitted. T057 asks about "the first CI run of the `test` job". The report says the `test` job passed on dc1debb in 11 s against a 60 s limit, and that the bundle check failed "on the first attempt". That wording suggests the run was re-attempted, but the report does not say whether the `test` job passed on its first attempt. I did not open the GitHub run links: scope was offline only.
- category: security
  severity: warn
  detail: `odoo/odoo_extract.py:70`: `JsonLinesFormatter` applies `redact()` to the line after `json.dumps`. A registered secret that contains `"`, `\`, or a control character is escaped by JSON first, so the plain-text replace in `odoo/odoo_client.py:75-76` would not match it at this layer. The first layer still covers every current field: the client redacts each `odoo_retry` field (`odoo_client.py:285-289`) and every exception message (`odoo_client.py:85`), and the extractor redacts `error` (`odoo_extract.py:273`, `:329`). So no leak path exists today. A future field that carries a raw secret with such characters would get past the sink mask. Applying `redact` to string values before serialising would close this.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
