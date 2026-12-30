# Offline implement review — claude — 2026-12-28 (round 3, after final repair round 2)

verdict: PRELIMINARY (not an official PASS)

## Summary
This is round 3 on `nsandrin-clean` (HEAD `00f619b` plus uncommitted F2–F6 work), after repair round 2. I reviewed the F8 offline changes: the F8 parts of README.md, tasks.md, contracts/operator-checklist.md, quickstart.md, implementation-report.md and everything under `operator/`. All 12 round-2 findings (codex 5 blocking and 3 warn, claude 4 warn) are fixed. I found no regression from the repair. No definition file, export or live/CI result exists or is claimed. Two new warn items remain, and there is no blocking finding. The feature stays incomplete: 20 of 42 tasks are ticked, and G1 plus every workspace step are pending.

## Offline checks run
Interpreter: `../work/f3-dev/Scripts/python.exe`. Nothing in the repository was changed.

- `pytest -q specs/007-dashboard-as-code/operator/selftest`: **114 passed**, as the report says.
- `pytest -q specs/007-dashboard-as-code/operator/test_dashboard_definition.py` on the current tree: **13 failed**, none skipped. The splitter fails on the eleven datasets. C-D1–C-D8 fail on the missing file with the "must come from a workspace export" message. C-B1–C-B4 fail on the missing entry.
- `ruff check specs/007-dashboard-as-code/operator`: all checks passed.
- I compared the round-2 quote-aware `strip_line_comments`/`normalise` with the earlier naive `--[^\n]*` strip, dataset by dataset:
  - On the working-tree SQL file (11 datasets) and the HEAD SQL file (10 datasets), every dataset normalises identically, so there is no C-D3 regression.
  - No dataset has a three-part name after the fixed location is removed.
  - The forbidden names appear only in working-tree datasets 5, 6 and 11, and in dataset 10's block. Dataset 10's hits come from the F6 "Stock page" banner comment at `src/03_dashboard_queries.sql:203`, a trap the run sheet now handles at B2.
- Quote-scan probes:
  - `SELECT '--' FROM other.demo.sales` is caught by C-D4.
  - `"a--b"`, `'it''s'` and `'a\'b'` are kept as literals.
  - `-- don't` is removed as a comment.
  - `a.b.c` is still found after a `/* it's */` block comment.
  - A block comment containing an apostrophe can make the scan keep a later `--` comment. That only affects text that is identical on both sides, or makes C-D3 fail when it should pass (the safe direction), so it is not a finding.
- `apply-bundle` on the working-tree `databricks.yml` and on `git show HEAD:databricks.yml`:
  - In both cases the merge adds 20 lines and removes none.
  - C-B2, C-B3 and C-B4 return no problems with the new immediate-child YAML helpers.
  - C-B1 reports only the missing definition file.
- `dashboard_tool.py split` on the HEAD SQL file gives exactly the ten C-D2 names in order.
- `git show HEAD:src/00_setup.sql` creates only the schema and the volume. The working-tree file adds the `gold_demand_forecast` placeholder at line 24. So the option A and option B D2/D6 split is accurate.
- `src/pipeline/retail_pipeline.sql:274` yields `forecast_missing` when `forecast_rows = 0`, which matches D7 under B.
- Artifacts:
  - There is no `src/dashboards/`, no `*.lvdash.json` anywhere, and no `.gitattributes`.
  - `databricks.yml` has no `variables:` or `dashboards:`; the snippet is not applied.
  - `git status` shows no F8 change outside `specs/007-dashboard-as-code/` except README.md.
- Not re-run: the option A simulation ("6 failed, 24 passed"). I reproduced it in round 2, and the repair round touched no file under `src/` or `tests/`.

## Earlier findings: status
Round 2, codex:
- **B1, C-D6 usage: fixed.** `_widget_query_refs` (`operator/test_dashboard_definition.py:207-220`) counts only `pages[].layout[].widget.queries[].query.datasetName`. Self-tests cover the page-level probe and three other places that are not widget queries.
- **B2, `--` in SQL strings: fixed.** The quote-aware scan is at `:137-167`, and both `normalise` (`:130`) and C-D4 (`:281`) use it. I verified it with the probes above.
- **B3, diagnostics: fixed.**
  - `normalise` labels removed keys with a contract name or a position (`operator/dashboard_tool.py:57-58`).
  - C-B4 says "values not shown" (`:473`).
  - C-D6 locations are positions only (`:219`).
- **B4, option B setup order: fixed.**
  - `operator/README.md:60,106,110-111`
  - `contracts/operator-checklist.md:44,48-49`
  - `operator/readme-landing-edits.md:44`
  - The A/B distinction matches the two `00_setup.sql` versions.
- **B5, U6: fixed.** The run sheet (`operator/README.md:121`), the checklist (`contracts/operator-checklist.md:61`) and the T029 U6 bullet all say: pull, E2, E3, then a title-only diff. On any other change, stop. Then restore the title and reconcile the local copy. There are no commits and no `--force`.
- **W1, YAML immediacy: fixed** (`:361-405`). The real bundle and the staged snippet still pass, as shown above.
- **W2, T030 dependency: fixed.** The tasks.md Phase 4 dependency line and the T030 text now use the E2 first normalised export, with a separate second scratch path.
- **W3, evidence wording: fixed.** D2 records yes/no only (`contracts/operator-checklist.md:44`, `operator/README.md:106`). V4 records the trusted-log outcomes only (`:128`, checklist `:70`).

Round 2, claude:
- **W1, B2 banner trap: fixed.**
  - `operator/README.md:62,79`
  - `contracts/operator-checklist.md:24`
- **W2, option A README passages: fixed.**
  - `operator/README.md:47,94`
  - `operator/readme-landing-edits.md:7`
- **W3, run sheet U6 E3: fixed** (`operator/README.md:121`).
- **W4, stale Execution notes: fixed.** The tasks.md "47 passed", T039 "final" and T042 bullets carry "superseded" markers.

Round 1 (claude 1 blocking and 8 warn, codex 6 blocking and 5 warn): all were confirmed fixed or justifiably open in round 2, and none regressed. I re-checked the following:
- C-D8 byte comparison (`:94-104,336-344`)
- the C-D3 `queryLines`-only rule (`:175-180`)
- the case-insensitive C-D7 and 16-hex rule (`:75-86`)
- the G1 → B → E1–E3 → L1–L4 → E4–E6 → L5 → D → U → V order
- `LIMIT 3` placed before the `;` (`:116`)

T006/T011 stay unticked, which is justified: the splitter self-test fails on eleven datasets until G1.

Regressions from repair round 2: none found. The round-1 residual risks are unchanged and documented, with an escalation path (`operator/README.md:136`):
- struct-field access such as `s.col.field` is flagged as a three-part name;
- the C-D7 16-hex false positive.

## Findings
- category: drift
  severity: warn
  detail: The conflict analysis overstates the cost of the dataset 1/9 rewording under option A.
  - **What the documents say:** `operator/README.md:33` says the T014/T015 rewording fails `test_datasets_1_to_10_are_unchanged` "under either option, unless the F6 fixture's two comment lines change in the same change". `implementation-report.md:86` says the rewordings "cannot be applied without changing an F6 fixture, under either option".
  - **Why that is wrong under A:** F8 lands from a tree *without* the F5/F6 tests and the F6 fixture (`operator/README.md:45`, `implementation-report.md:95`). So in the A landing change the rewording breaks no test, and the A landing needs no F6 fixture change or approval. The fixture's lines 8 and 179 (`tests/pipeline/fixtures/dashboard_queries_pre_f6.sql`) only have to follow the reworded comments later, when F6 is committed on top of F8. That later change already needs fixture work for datasets 5/6 (`operator/README.md:46`).
  - **Why it stays a warn:** the operator instructions are safe as written ("whatever the decision requires", L1 at `operator/README.md:91`). The wording only affects how the coordinator weighs A against B at G1. Suggested fix: say that under A the fixture change moves to the later F6 commit, and that only B needs it in the F8 landing change.
- category: drift
  severity: warn
  detail: The README remote-edit recovery skips the check steps of the run sheet.
  - **What README says:** the "modified remotely" paragraph (`README.md:211`) tells developers to "pull …, normalise it, review the diff, then commit and deploy".
  - **What it leaves out:** the run sheet's U6 found in round 2 that a pull can bring back qualifiers, warehouse ids or user paths, so U6 now runs E3 (`dashboard_tool.py check`) before looking at the diff (`operator/README.md:121`). The README paragraph does not mention step 5 of its own loop (`python -m pytest -q tests/test_dashboard_definition.py`) or `check` before the commit.
  - **Why it stays a warn:** CI still runs the test module after landing, so a bad pull would fail the PR rather than deploy. The text also matches the T028 wording. Suggested fix, best at landing time: add "run the tests (step 5)" to the paragraph.

## What I checked and found sound
- **No invented artifacts.**
  - Every self-test fixture is generated in `tmp_path` and marked SYNTHETIC (`selftest/test_validators_on_synthetic_fixtures.py:1-24,72`).
  - The checklist G1 table and every results row (`contracts/operator-checklist.md:15-17,95-126`) are `pending` with a reason.
  - README "Tested so far" (`README.md:310`), the report and the tasks.md notes claim no export, deploy or CI result.
  - T031 is ticked from a read-only inspection of `ci.yml`.
  - Tick count: 20 `[X]` and 22 `[ ]` in tasks.md, matching the report table.
- **Validators against the contracts.**
  - C-D1–C-D8 and C-B1–C-B4 are enforced as written in `contracts/dashboard-definition.md` and `contracts/bundle-resource.md`.
  - The C-D3 normalisation follows the four contract steps on both sides.
  - The C-D4 forbidden list equals the contract list. It is searched in the raw text, so comments count as the contract's "no query contains" wording requires.
  - C-D6 checks the page count and resolved usage of internal `name`s only.
  - C-D8 compares bytes.
  - C-B4 reads the pipeline literals and `notebook_task.base_parameters` of `demand_forecast`.
  - `load_definition` fails and never skips.
  - The tool loads its rules from the module, so the two cannot drift apart.
- **Operator instructions.**
  - They are complete and ordered, and each step needs only the steps above it.
  - There are explicit stop points: G1 missing, a D3 CLI rejection, U6 unrelated changes, and V4 without secrets (never `passed`).
  - There are no secrets or environment values; placeholders are `<draft path>`, `<tmp>`, `<scratch>` and `<id>`.
  - `verify_prerequisites.sql` is read-only and lists the nine Part A objects.
  - Credentials are never stored.
- **Conflict analysis and the two landing options.** Both options are accurate, apart from the first warn above.
  - A: the six F5/F6 tests and the HEAD-tree landing.
  - B: spec, data-model, C-D2/C-D4/C-D6, the C-B5 baseline, the checklist, the test constants, the self-test, `verify_prerequisites.sql`, the README text, and the split setup.
  - The decision is left to the coordinator at G1.

## Checklist
- Tasks completed match tasks.md ticks: PASS. 20/42 ticked; the staged-copy ticks for T004–T005/T007–T010 are disclosed.
- Contracts honoured (CLI, events, data): PASS. The staged validators enforce C-D1–C-D8 and C-B1–C-B4; the workspace parts are pending.
- No secret leakage in code or logs: PASS.
- Blocking tasks have corresponding tests: PASS. The staged module plus 114 synthetic self-tests; the run on the real file is pending.

## Pending work
- **G1 (coordinator decision): A or B.**
  - The decision covers the uncommitted F4/F5 datasets 5/6 and F6 dataset 11 in `src/03_dashboard_queries.sql`, the F6 `refresh_stock_cover` job task in `databricks.yml`, the F5/F6 tests, and the F6 fixture that blocks T014/T015.
  - Under A: produce the landing tree without the F4–F6 changes and carry F8's own README passages into it (L4). The F6 fixture's comment lines follow later, with F6.
  - Under B: re-plan, then make the listed spec, data-model, contract, checklist, test-constant, self-test, `verify_prerequisites.sql` and README changes before B1, and approve the F6 fixture comment-line change in the landing change.
- **Stage B (B1–B4; T019)**, in a build workspace in the decided shape: data, CRM files, pipeline, metric view, forecast, on-page filters.
- **Stage E** (T020, T021, T026, T030):
  - E1: the genuine `bundle generate dashboard` export (the `.lvdash.json` does not exist yet).
  - E2: normalise with `--strip-location-keys` and save the first normalised export.
  - E3: `check --sql <landing SQL>`.
  - E4: 13 passed, the deliberate breaks, the C-D3 drift demonstration and the full suite.
  - E5: a byte-for-byte repeat export.
  - E6: review the change set.
- **Landing L1–L5** (T012–T018, T022; closes T006/T011):
  - the SQL file in the decided state with the dataset 1/9 rewordings;
  - `apply-bundle`;
  - copy the test module to `tests/`;
  - the README landing edits and `.gitattributes`;
  - commit and PR.
- **Stage D (D1–D8; T023, T024)**: clean-workspace validate (first proof of CLI 1.32.0 `dataset_catalog`/`dataset_schema` support and of the warehouse lookup), deploy before any table, location probe, pipeline, metric view, forecast-missing check, forecast.
- **Stage U (U1–U6; T029)**: the `LIMIT 3` round trip, the remote-edit guard and the recovery without `--force`.
- **Stage V (V1–V6; T025, T032, T033, T037)**: rendering per page, B2B evidence, location, README walk-through. The CI checks V4/V5 need the `DATABRICKS_HOST`/`DATABRICKS_TOKEN` secrets and a "Serverless Starter Warehouse" in the CI workspace.
- **Offline (no further repair round):** the two warn items above can be folded into the G1 re-plan or the landing change.
