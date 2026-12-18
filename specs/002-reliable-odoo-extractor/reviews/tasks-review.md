# Review — tasks — 2026-12-18

verdict: PASS

## Summary
tasks.md covers every point of the F2 entry and follows the plan review's decisions, but it has a CI-gate ordering problem, a jitter/max-wait test conflict and a few smaller gaps that the implementer should settle.

## Findings
- category: coherence
  severity: warn
  detail: T003 turns on `pytest --cov --cov-fail-under=80` in Phase 1, together with T002's `source = ["odoo"]`. With `source` set, unimported files count as 0%, so CI fails from T003 until enough tests exist (T030). This contradicts "Each step leaves ruff and pytest green" (Implementation Strategy). Move the CI change to after T030, or into Phase 7.
- category: coherence
  severity: warn
  detail: T036 requires that a retry loop "never sleeps longer than `max_wait` seconds", but data-model.md defines the wait as `min(max_delay, ...)` plus jitter (default 0.1), so the wait can exceed the cap. T014 sets `jitter=0` and T036 does not. T020 also never says that `--max-wait` maps to `RetryPolicy.max_delay`. Either apply the cap after jitter (and say so in data-model.md) or make T036 use `jitter=0`, and state the mapping in T020.
- category: coherence
  severity: warn
  detail: T021 says to check "five spec-side artifacts" but names four (research R10, plan.md, data-model.md, contracts/cli.md). It also says all of them already carry the merge-on-`--full` wording, the `retry=False` note and the exit-code 2 behaviour. plan.md does not mention the merge rule or exit code 2 at all, and research.md has no merge wording (R6 and R7 are silent). The task is more than "a check, not a rewrite". Fix the count and list which artifact needs which edit.
- category: gaps
  severity: warn
  detail: FR-008 requires "the log stating which model failed and why". T020 and T022 deliberately make an upload failure emit only `model_done` with `delivery: "failed"` and no error text, because contracts/log-events.md has no error field there. The reason for an upload failure is lost. Add an optional `error` field to `model_done` in the contract, or emit `model_failed` for uploads, and update T020 and T022.
- category: gaps
  severity: warn
  detail: T010 treats an empty state file as its own case ("missing, empty or corrupt"), but log-events.md allows only `missing`, `corrupt` and `full_flag` as `state_reset` reasons. State that empty maps to `corrupt`. Also unspecified: `--full` combined with a missing or corrupt file (which reason is emitted), and what `model_failed.attempts` holds for a non-retried `OdooRequestError` (presumably 1). T022 should pin these.
- category: coverage
  severity: warn
  detail: F2 asks for tests with a mocked JSON-2 API "for example with `responses`". The tasks use the injected `FakeSession` (plan R9), which is consistent with the plan. All F2 test topics map to tasks: many2one, many2many and `false` (T028), pagination (T029), watermark (T008, T009), retry (T014, T015) and key leakage (T023, T024, T035). The 80% gate is in T003 and T030. No point of the F2 entry is missed.
- category: gaps
  severity: warn
  detail: The `now` parameter of `run()` appears in the signature (T007) but no task says what it controls (the output file's UTC stamp and `_extracted_at`) or tests it. T028 and T029 will need it for deterministic file names, so name its purpose in T007.

## Checklist
- Coverage of F2 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
