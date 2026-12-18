# Review — plan — 2026-12-18

verdict: PASS

## Summary
The plan covers every point of the F2 entry and fixes the defaults the spec left open; it has two small internal inconsistencies and one state-handling edge case to settle before tasks.

## Findings
- category: coherence
  severity: warn
  detail: The `run()` signature differs between artifacts. research.md R10 says `run(client, args, uploader=None, now=None)`, while contracts/cli.md says `run(client, out, volume, state_path, full=False, uploader=None, now=None) -> int`. Tasks and tests will be written against one of them, so pick one (the contract is the more explicit) and align R10.
- category: gaps
  severity: warn
  detail: data-model.md says `--full` ignores existing entries, and the state file is rewritten after every committed model. If the run starts from an empty dict (as the current code does for `--full`, and as a corrupt-file reset would), a failure on a later model leaves that model's previous marker missing from the saved file. The next run then re-extracts it in full. This duplicates data rather than losing it, but it contradicts the spirit of FR-006/FR-009. State whether the saved file merges with the prior entries or only starts fresh on `--full`.
- category: coherence
  severity: warn
  detail: research.md R2 adds `call(..., retry=False)` for write calls so the seed script's `create` is not retried. Design Decisions in plan.md do not mention it, and the plan says the seed script is "unchanged". `OdooClient.create` has to pass `retry=False` internally for this to hold. Add it to Design Decision 1 or the task list so it is not missed (odoo_client.py:62).
- category: coverage
  severity: warn
  detail: contracts/cli.md adds `--max-attempts` and `--max-wait` and a new exit code 2 for auth failure or a missing key. The spec only asks for a configurable retry limit (FR-001) and a failing outcome (FR-008). This is consistent but additive. Confirm that a missing key currently exits non-zero, since the contract calls it "unchanged" while assigning it code 2.
- category: gaps
  severity: warn
  detail: The constitution is the unfilled template, so the Constitution Check gates on CLAUDE.md rules instead. This is acknowledged in the plan and does not block tasks.
- category: coverage
  severity: warn
  detail: The F2 entry suggests mocking with `responses`. The plan uses an injected fake session instead (R9), with reasons given. The F2 test list (many2one, many2many, `false`, pagination, watermark, retry) and the extra secret-leak test all map to the four planned test files. Nothing is missed, but `test_normalize_and_paging.py` is the only file for FR-011/FR-012. Check that many2many/one2many coverage is in it. The current `normalize` does keep lists of ids, so FR-011 matches the code, which settles the specify review's open question.

## Checklist
- Coverage of F2 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
