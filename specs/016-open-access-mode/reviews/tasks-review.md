# Review — tasks — 2026-12-23

verdict: PASS

## Summary
The tasks cover every point of the F7b entry, the spec requirements and the plan's design, and the baseline hashes and job graph they rely on match the repository; the findings are warnings that can be fixed during implementation.

## Findings
- category: coherence
  severity: warn
  detail: T011 asks for a "`# Databricks notebook source` header" in `src/05_access_control_open.sql`. That is the `.py` form. SQL notebooks here start with `-- Databricks notebook source`, and `sqlfluff` with the `databricks` dialect fails on the `#` line ("Unable to lex characters: '#'"), so T018 could not pass as written. T012 names no header for `src/05_access_mode_check.sql`. Use the `--` header in both.

- category: coverage
  severity: warn
  detail: No task says what `open` mode means for the `retail-*` group steps outside `retail_daily`. `src/01c_stream_reconciliation.sql` grants to `retail-hq` and the region groups (README, stream section), and `genie/genie_space_setup.md` shares the space with "the seven groups"; neither can be followed on a workspace without groups. The F7b entry covers "F7–F10", so this is not required, but T022 could say in one line that these steps are out of scope in `open` mode.

- category: coherence
  severity: warn
  detail: The format section defines `[P]` as "different files and no dependency on an unfinished task", yet T004 to T007 are all marked `[P]` and write `tests/test_open_access_sql.py`, and T009 and T010 both write `tests/test_open_access_bundle.py`. Also, the tasks' own decision ids D1 to D5 reuse the plan and research ids with other meanings (T025 "D5" is the job-split fallback, while research D5 is the `retail-hq` rule).

- category: coherence
  severity: warn
  detail: T003 and research R3 say the hashes were checked "on 2026-12-24", which is after the date of this review (2026-12-23). The four hashes do match the current working tree; only the date is wrong.

## Checklist
- Coverage of F7b entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
