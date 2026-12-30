# Implementation report: F8 dashboard as code

**Date**: 2026-12-28 | **Branch**: `nsandrin-clean` (HEAD `00f619b` plus uncommitted F2–F6 work) | **Status**: **offline-prepared, workspace export pending**

No Databricks workspace, CI secrets, Odoo or real data were available or used. No definition file was written, stubbed or synthesized, and no export, CI or live result is claimed. Nothing was staged, committed or pushed.

## Tasks: 20 of 42 ticked

| Ticked | Tasks |
| --- | --- |
| Setup | T001, T002, T003 |
| Test helpers and tests (staged in `operator/`) | T004, T005, T007, T008, T009, T010 |
| README edit loop | T027, T028 |
| CI confirmation | T031 |
| Checklist | T034, T035, T036 |
| Polish | T038, T039, T040, T041, T042 |

| Not ticked | Reason |
| --- | --- |
| T006, T011 | Written and run, but the splitter self-test fails on the current working tree (eleven datasets, F6). It passes on the HEAD SQL file. Blocked by the cross-feature conflict. |
| T012, T013 | Staged as `operator/databricks-dashboard-resource.yml`; adding it now breaks `bundle validate` (landing order). |
| T014, T015 | Applied, then reverted: the uncommitted F6 test pins datasets 1–10 byte for byte (see conflict). Staged in `operator/readme-landing-edits.md` §0. |
| T016, T017, T018 | Staged in `operator/readme-landing-edits.md` (KPI row with T014; bundle and run-order text must land with the file, tasks-review warning 4). |
| T019, T020, T023, T024, T025, T029, T030, T037 | pending: no workspace available |
| T021, T022, T026 | pending: need the exported file (no workspace available) |
| T032, T033 | pending: CI secrets not configured / landing change not opened |

## Files changed

New (all under `specs/007-dashboard-as-code/`):

- `operator/README.md`: ordered run sheet B → E → L (landing) → D → U → V, and the cross-feature conflict.
- `operator/test_dashboard_definition.py`: staged test module, 13 tests (C-D1–C-D8, C-B1–C-B4, splitter self-test). Standard library only. Fails, never skips, without the file or the entry.
- `operator/dashboard_tool.py`: `normalise` (E2/E3, LF, optional removal of per-dataset catalog/schema keys, never edits queries), `check` (all C-D rules and C-B2–C-B4 on any file), `split`, `apply-bundle` (inserts the snippet; original lines kept). It uses the rules from the test module.
- `operator/databricks-dashboard-resource.yml`: variables and the dashboard entry, as in contract C-B.
- `operator/readme-landing-edits.md`: comment rewordings, KPI row, and the README bundle/run-order/files-table edits for the landing change.
- `operator/verify_prerequisites.sql`: read-only workspace check for B1/D6–D8/V2 (lints and parses).
- `operator/selftest/test_validators_on_synthetic_fixtures.py`: 47 tests on fixtures generated at run time in a temp dir, labelled SYNTHETIC (92 after repair round 1, 114 after repair round 2, below). Not on the default pytest path.
- `implementation-report.md` (this file).

Edited:

- `README.md`: "Changing the dashboard (edit loop)" paragraph (T027/T028) and one sentence in "Tested so far" (T038). Only lines were added; F4–F6 README edits were kept.
- `specs/007-dashboard-as-code/tasks.md`: ticks and Execution notes.
- `specs/007-dashboard-as-code/contracts/operator-checklist.md`: pointer to the run sheet, E6 wording, two mapping rows, and a per-step results table (all `pending`).
- `specs/007-dashboard-as-code/quickstart.md`: staged-module note, and the Windows normalise note.

Not changed by F8: `databricks.yml` and `src/03_dashboard_queries.sql` (byte-identical to their state before this run), `.github/`, `requirements-*.txt`, pipeline SQL, notebooks, `odoo/`, `genie/`, `specs/001`–`006`, every review file and `../outputs`.

## Commands and results

Interpreter: `../work/f3-dev/Scripts/python.exe` (Python 3.11.18). Run from the repository root.

| Command | Baseline (T001) | Final (T039) |
| --- | --- | --- |
| `ruff check .` | All checks passed | All checks passed |
| `sqlfluff lint src` | no violations | no violations |
| `python -m pytest -q --durations=5 --cov` | 510 passed, coverage 100% | 510 passed, coverage 100% |
| `python -m pytest -q specs/007-dashboard-as-code/operator/selftest` | — | 47 passed (92 passed after repair round 1, 114 after repair round 2) |
| `python -m pytest -q specs/007-dashboard-as-code/operator/test_dashboard_definition.py` (current tree) | — | 13 failed (expected: no file, no entry, eleven datasets) |
| same module in a simulated landing state (HEAD SQL, no file) | — | 12 failed, 1 passed (splitter self-test passes) |
| `sqlfluff lint` / `parse` on `operator/verify_prerequisites.sql` | — | no violations, parses |
| `ruff check specs/007-dashboard-as-code/operator` | — | All checks passed |

Intermediate run: with the dataset 1/9 comment rewordings applied, the full suite gave **1 failed, 509 passed** (`tests/pipeline/test_stock_cover_alert.py::test_datasets_1_to_10_are_unchanged`). The rewordings were reverted. The F6 test was not touched.

## Review warnings: how they were handled

- **plan-review 1 (CI red before the file)**: nothing lands early. The test module, the bundle entry and the README bundle text are staged in `operator/`. The module fails without the file (the selftest shows it never skips).
- **plan-review 2 (dataset 9 header)**: the rewording is staged with T014 in `readme-landing-edits.md` §0. The C-D widget table and B3 keep the lost-reasons chart on dataset 10. The checklist mapping row mentions it.
- **plan-review 3 (C-B scope)**: the module covers C-B1–C-B4.
- **plan-review 4 (splitter)**: the name is the first token after `-- Dataset N:`. Banners and separators fall away as comments. Shown on synthetic SQL with "(uses the metric view)" and a banner block.
- **tasks-review 1 (T041 exceptions)**: the scan recorded the real exceptions: README links at line 5 and the Free Edition link, and the `databricks.yml` header placeholder.
- **tasks-review 2 (widget references)**: C-D6 maps `datasetName` through `datasets[].name` to `displayName`. A selftest covers it. Page grouping stays operator step V1.
- **tasks-review 3 (E5 dependency)**: the run sheet and checklist row make E5 depend on the build workspace (B), not on D.
- **tasks-review 4 (landing set and E6)**: the README bundle/run-order edits are held in `readme-landing-edits.md`. Checklist E6 now lists the T022 change set.
- **specify-review warnings** (dataset 8 zeros, SC-004 split, Touches expansion, platform names): reflected in the run sheet (V2, E5), the staged README text and `verify_prerequisites.sql`.
- **Found during implementation**: on Windows, `python -m json.tool` writes CRLF (observed). In the first run the test read the file with universal newlines, so CRLF was in fact **not** rejected; repair round 1 corrected this (C-D8 now compares bytes, and the landing change adds a `.gitattributes` `eol=lf` rule). Quickstart, README and the run sheet now use `dashboard_tool.py normalise` on every platform. Global-filter pages would count as an extra page under C-D6, so B4 asks for filter widgets on the page.

## Cross-feature conflict (needs a coordinator decision)

The F8 artifacts were written against HEAD. The working tree also holds uncommitted F4/F5/F6 changes to the same files:

1. **`src/03_dashboard_queries.sql` datasets 5 and 6.** They read `forecast_p10`, `forecast_p90` and `demand_type`, which are F8 Part B planned names. A definition built from them fails C-D4 and the "actual objects only" invariant. A definition built from the HEAD text fails C-D3 against the current file.
2. **Dataset 11 `stock_cover_watchlist`** (F6) reads `gold_stock_cover` on a fourth page. It breaks the C-D2/C-D6 counts and the splitter self-test, which expects ten names.
3. **F5/F6 tests on the SQL file.** `tests/test_notebook_b2b.py` runs datasets 5/6 and checks their header comments. `tests/pipeline/test_stock_cover_alert.py` checks dataset 11 and, in `test_datasets_1_to_10_are_unchanged`, pins datasets 1–10 (comments included) to the fixture `tests/pipeline/fixtures/dashboard_queries_pre_f6.sql`, which carries the F4/F5 text of datasets 5/6. Because of that test, F8's required comment rewordings (FR-005, plan-review 2) cannot be applied without changing an F6 fixture, under either option.
4. **`databricks.yml`.** The jobs block has an F6 third task. C-B5 holds against the working tree (F8 only inserts lines) but not against HEAD. The F8 change itself never touches the jobs block.
5. **README** now describes eleven datasets on four pages. The staged landing edits must be applied against the README that is current at landing time.

**Decision gate G1, before any B or E step.** The coordinator chooses; this report does not. Full text in `operator/README.md`, "Cross-feature conflict", and the gate table in `contracts/operator-checklist.md`.

- **(A) Land F8 on the pre-F4–F6 dashboard state.** Build ten datasets on three pages with the HEAD (`00f619b`) text for datasets 5 and 6 and no dataset 11; the F8 spec, contracts and tests stay as they are. **Cost** (reproduced offline in a temporary copy of the working tree outside Git, with only the SQL file replaced by the HEAD version: **6 failed, 24 passed** in `tests/pipeline/test_stock_cover_alert.py` and `tests/test_notebook_b2b.py`):
  - F5, `tests/test_notebook_b2b.py`: `test_dashboard_datasets_with_b2b_rows`, `test_dashboard_datasets_after_a_skipped_b2b_step` (need the `b2b_contracts` series, the `units_p10`/`units_p90` columns and the `demand_type` filter), `test_dashboard_datasets_5_and_6_state_the_demand_type_dependency` (header lines);
  - F6, `tests/pipeline/test_stock_cover_alert.py`: `test_dataset_11_orders_by_cover_with_undefined_last`, `test_dataset_11_text`, `test_datasets_1_to_10_are_unchanged` (its fixture carries the F4/F5 datasets 5/6, 10 matches for `forecast_p10`/`demand_type`, so it fails on more than the comment lines);
  - so A cannot land from the current working tree: E4 (full suite) would fail. A lands from a tree without the uncommitted F4–F6 SQL, test, fixture, jobs-block and README changes (C-B5 then against the two-task HEAD jobs block); F4–F6 can only be committed afterwards, once their dashboard changes have gone through the F8 edit loop together with the option B test-constant and contract changes; the F6 parts of the staged README text are dropped at landing.
- **(B) Amend F8 to the F4–F6 state.** Re-run `/speckit-plan` and `/speckit-tasks`, then before B1: spec.md (Current State, FR-002, FR-003, FR-020, SC-001 eleven datasets, SC-002 four pages, the entity and assumption lines); data-model.md (Part A adds `gold_stock_cover` and the `forecast_p10`/`forecast_p90`/`demand_type` columns; Part B keeps `model_set_run_id`, `silver_inventory`, the CRM category column); contract C-D2 (add `stock_cover_watchlist`), C-D4 (forbidden list `model_set_run_id`, `silver_inventory`), C-D6 (four pages, Stock = dataset 11), the widget table (dataset 5 band and series; dataset 11 table and counter); C-B5 baseline = the three-task jobs block; checklist B1/B2/B4/D4/D7/V1 and mapping; **staged test constants** `EXPECTED_NAMES` + `"stock_cover_watchlist"`, `EXPECTED_PAGES = 4`, `FORBIDDEN_PLANNED = ("model_set_run_id", "silver_inventory")`, and the names/docstrings of the splitter, C-D2 and C-D6 tests; self-test `synthetic_definition()` with four pages; `verify_prerequisites.sql` adds `gold_stock_cover` and the forecast column check; landing README text with eleven datasets on four pages. The F4–F6 tests stay unchanged. The dataset 1/9 comment rewording still needs the F6 fixture's two comment lines changed in the same change, which needs the coordinator's approval.

What the operator builds therefore depends on G1: under A the ten datasets with the HEAD text for datasets 5 and 6; under B the amended contract. No other feature's change was reverted. The only revert was of F8's own two comment edits.

## Pending workspace steps (operator)

Every checklist step B1–V6 is `pending` in `contracts/operator-checklist.md`, and the G1 gate is `pending`. In order (details in `operator/README.md`; each step needs only the steps before it):

1. **G1**: coordinator decision A or B, including the F5/F6 tests and the F6 fixture; under B the listed spec, contract and test-constant changes first.
2. **B1–B4**: build the draft in a workspace with data, CRM files, a pipeline run, the metric view and a forecast run, in the decided shape, with on-page filters.
3. **E1–E3**: `databricks bundle generate dashboard`; `dashboard_tool.py normalise --strip-location-keys` (keep a scratch copy as the first normalised export); `dashboard_tool.py check --sql <landing SQL file>`.
4. **L1–L4** (local, uncommitted): SQL file in the decided state plus the comment rewordings; `apply-bundle`; copy the test module to `tests/`; README landing edits and the `.gitattributes` line.
5. **E4** (13 passed, the deliberate breaks, the C-D3 drift demonstration, the full suite), **E5** (second export compared with the first normalised export), **E6** (diff plus the full contents of the new files), then **L5** commit and PR (T021, T022, T026, T030).
6. **D1–D8**: validate, deploy before any tables exist (under B with the split setup: the `gold_demand_forecast` placeholder cell of `src/00_setup.sql` runs only in D6), the schema probe, the pipeline, the metric view, the forecast-missing check, the forecast (T023, T024).
7. **U1–U6**: the LIMIT 3 round trip (clause inserted before the SQL file's `;`), then the remote-edit guard (T029).
8. **V1–V6**: rendering per page, B2B evidence, location, CI V4/V5 (needs secrets), the README walk-through (T025, T032, T033, T037).

## Repair round 1 (2026-12-28)

Inputs: the archived preliminary reviews `reviews/history/offline-round-1/offline-codex.md` (6 blocking, 5 warn) and `offline-claude.md` (1 blocking, 8 warn). Both were left unchanged; no review file was written. Each validator fix started with a failing synthetic self-test: after adding the new self-tests and before changing the validators, `pytest -q specs/007-dashboard-as-code/operator/selftest` gave **37 failed, 55 passed**; after the fixes, **92 passed**.

| Finding | Status | Change |
| --- | --- | --- |
| codex B1, C-D6 references | fixed | `check_cd6` resolves `datasetName` only to a dataset `name` that is present and unique. A displayName, an unknown id, a missing or a shared internal name each fail; usage counts only resolved references. Self-tests: display-name reference (now a real displayName instead of `unknown_id`), extra widget naming a displayName while every dataset is used, duplicate and missing internal names. |
| codex B2 / claude W1, C-D8 bytes | fixed | `load_definition` decodes the bytes without newline translation; `check_cd8` compares bytes (accepts bytes or that text). CRLF, a single CRLF, a BOM, an extra or missing final newline fail. The self-test that accepted CRLF was replaced by `test_crlf_file_fails_cd8`. Landing adds `src/dashboards/*.lvdash.json text eol=lf` to `.gitattributes` (`operator/readme-landing-edits.md` §5). The false claims (report, quickstart, run sheet, README step 3) are corrected; the checklist E2 row uses the tool. Self-test fixtures are written as LF bytes (`write_text` writes CRLF on Windows). |
| codex B3, C-D4 location guard | fixed | Three-part names with whitespace around the dots, line breaks and back-quoted identifiers (including punctuation inside the quotes) are caught; `workspace . retail_demo` in any spacing/quoting/case is caught; `queryLines` and any `query` string are both checked. Function calls `a.b.c(...)` and two-part names stay allowed; no false positive on the HEAD or the current SQL file. |
| codex B4, diagnostics | fixed | C-D7 reports rule and line numbers; C-B3 reports the line number; C-D2 reports missing contract names and the positions of unexpected ones; C-D3/C-D4/C-D5/C-D6 label datasets by position (displayName only if it is a contract name) and widget references by JSON path; C-B1/C-B2 no longer echo values. Self-tests check messages and the `dashboard_tool.py check` output for synthetic e-mail, token, URL, path and hex values. |
| codex B4 (second part) / claude W4, narrow C-D7/C-B3 | fixed | C-D7 is case-insensitive (`HTTPS://`, `DAPI…`, `WAREHOUSE_ID`, `/users/`) and rejects a bare 16-hex id (either case) in the JSON (C-B3 "or the JSON"); the C-B3 bundle check accepts upper-case hex. |
| codex B5, run sheet ordering | fixed | Gate G1 before any B/E step; L1–L4 prepare the landing files locally before E4; E3 uses `check` without `--bundle`; E5 compares with the first normalised export saved in E2; E6 reviews new file contents; L5 commits. Checklist: G1 table, E2–E6 rows, result reasons. Quickstart lists G1. |
| codex B6 / claude B1, option A cost | fixed (decision not taken) | Six F5/F6 tests and the F6 fixture named everywhere (`operator/README.md`, this report, `operator/readme-landing-edits.md` §0); option B written out with its exact spec, contract and test-constant changes. |
| codex W1, C-D3 `queryLines` | fixed | Only an array of strings counts; a matching fallback `query` no longer passes C-D3. |
| codex W2, T026 drift demonstration | fixed | E4 now has the negative (JSON only fails) and positive (both files pass) step, then revert. |
| codex W3, T034 object count | fixed | Checklist B1 says nine source objects supporting the ten datasets and runs `verify_prerequisites.sql`; D8 runs the forecast counts only after the forecast. |
| codex W4, T029 `LIMIT 3` | fixed | Run sheet and checklist U1 insert the clause before the `;`. |
| codex W5, self-test after L2 | fixed | Absence and insertion cases use a synthetic pre-insertion `databricks.yml`; a read-only test on the repository bundle works before and after L2. |
| claude W2, stale tool names | fixed | Module docstring and the C-D8 message name `dashboard_tool.py` (`check`, `normalise`). |
| claude W5, E4 needs L2 | fixed | See codex B5. |
| claude W6, checklist E2 row | fixed | E2 uses `dashboard_tool.py normalise … --strip-location-keys`, with the Windows note. |
| claude W7, tick path | fixed (note) | tasks.md Execution notes say the T004–T005/T007–T010 ticks are true for the staged copy until L3. No tick changed. |
| claude W8, option B test constants | fixed | Listed under option B above and in the run sheet. |
| claude W9, README `json.tool` command | fixed | README edit-loop step 3 gives the full `dashboard_tool.py normalise <file> <tmp> --strip-location-keys` form. |
| claude W3, T006/T011 | not changed | Still correctly unticked; the splitter self-test fails on the current tree until G1 is resolved. |

Repair commands (interpreter `../work/f3-dev/Scripts/python.exe`, from the repository root):

| Command | Result |
| --- | --- |
| `python -m pytest -q specs/007-dashboard-as-code/operator/selftest` | 92 passed (37 failed before the validator fixes) |
| `python -m pytest -q specs/007-dashboard-as-code/operator/test_dashboard_definition.py` (current tree) | 13 failed (expected: no file, no entry, eleven datasets) |
| same module in a temp copy with the HEAD SQL file and no definition | 12 failed, 1 passed (splitter self-test passes) |
| option A simulation (temp copy, HEAD SQL file): `pytest tests/pipeline/test_stock_cover_alert.py tests/test_notebook_b2b.py` | 6 failed, 24 passed |
| `ruff check .` | All checks passed |
| `sqlfluff lint src` | no violations |
| `sqlfluff lint specs/007-dashboard-as-code/operator/verify_prerequisites.sql` | no violations |
| `python -m pytest -q --durations=5 --cov` | 510 passed, coverage 100% |

Files changed in this round: `operator/test_dashboard_definition.py`, `operator/selftest/test_validators_on_synthetic_fixtures.py`, `operator/dashboard_tool.py` (docstring), `operator/databricks-dashboard-resource.yml` (header comment), `operator/README.md`, `operator/readme-landing-edits.md`, `contracts/operator-checklist.md`, `contracts/dashboard-definition.md` (C-D8 wording), `quickstart.md`, `tasks.md` (Execution notes only), this report, and `README.md` (edit-loop step 3 only). Not changed: `databricks.yml`, `src/03_dashboard_queries.sql`, any F1–F6 file or test, `.github/`, the archived reviews. Tasks ticked: still 20 of 42.

Residual risk: the C-D7 16-hex rule now covers the whole definition text. A genuine export with a 16-hex value that is not a warehouse id would fail it; the run sheet says to record the line number and escalate rather than edit the rule.

## Repair round 2 (2026-12-28, final)

Inputs: the archived preliminary reviews `reviews/history/offline-round-2/offline-codex.md` (5 blocking, 3 warn) and `offline-claude.md` (0 blocking, 4 warn), with round 1 in `history/offline-round-1/` for context. Both were left unchanged, and no review file was written. G1 (option A or B) stays undecided. Every validator fix started with a failing synthetic self-test. After the new self-tests were added and before the validators changed, `pytest -q specs/007-dashboard-as-code/operator/selftest` gave **21 failed, 93 passed**. After the fixes it gave **114 passed**. No round-1 self-test was changed or removed.

| Finding | Status | Change |
| --- | --- | --- |
| codex B1, C-D6 usage (T009) | fixed | `check_cd6` counts only `pages[].layout[].widget.queries[].query.datasetName`. A `datasetName` anywhere else under pages (a page-level key, a layout item, a widget spec) is not usage. New self-tests: the reviewer's probe (first layout item removed, `pages[0].datasetName = "syn01"`) fails C-D6 with "not used by any widget", plus three other non-widget places. |
| codex B2, `--` inside SQL strings (T008, C-D3/C-D4) | fixed | `strip_line_comments` is a quote-aware scan. `--` inside `'…'`, `"…"` (backslash escapes, doubled quotes) and `` `…` `` (doubled backticks) is kept. `normalise` (C-D3) and the C-D4 three-part check both use it. The probe `SELECT '--' FROM other.demo.sales` now fails C-D4. `SELECT '--' FROM other_table` against `SELECT '--' FROM local_sales;` fails C-D3, and the same text on both sides passes. On the HEAD and the working-tree SQL files, every dataset normalises exactly as before (datasets 5 and 6 still differ between the two files, as in the conflict table). |
| codex B3, diagnostics (T009/T010, E2) | fixed | `dashboard_tool.py normalise` labels removed keys with the contract displayName or `dataset N`, never an unvalidated value. C-B4 problems no longer show the default or the parameter value. C-D6 locations are `page N widget M query K` (positions only, no JSON keys). New self-tests: the `normalise` CLI output with a synthetic e-mail as displayName, C-B4 messages with a synthetic e-mail default and token-like parameter, C-D6 locations with sensitive JSON keys, and a landing simulation whose full pytest output (stdout and stderr) carries none of the synthetic sensitive values, while C-D2, C-D5, C-D6, C-D7 and C-B4 fail. |
| codex B4, option B setup order (T023/T034) | fixed (G1 open) | Under B, D2 runs only the schema and volume cells and the `LIST` check of `src/00_setup.sql`, loads the `inventory/` files and checks that the schema has no table. The `gold_demand_forecast` placeholder cell runs in D6, after D4/D5 and before the pipeline. D7 under B expects datasets 5–6 with no rows and dataset 11 with `undefined_reason` `forecast_missing`. Under A the A-tree setup has no placeholder, so the steps hold as written. Run sheet (option B list, D2, D6, D7), checklist D2/D6/D7, `readme-landing-edits.md` step 9 wording per baseline, T023 text and this report are aligned. |
| codex B5, U6 (T029, C-B7) | fixed | Run sheet and checklist U6: pull, E2, E3, then check that the diff shows only the title. Stop and escalate on any other change. Restore the original title in the isolated workspace, pull, E2 and E3 again, and reconcile the local copy (restore it from Git if a difference remains). Then deploy without `--force`. Nothing is committed and no deploy uses `--force`. T029's U6 bullet says the same. |
| codex W1, YAML immediacy (T010) | fixed | `yaml_block` and `yaml_value` accept a key only as an immediate child at each level (key column of `- key:` items counted after the dash). C-B4 now reads `notebook_task.base_parameters`. New self-tests: `dataset_schema` under an unrelated child of the dashboard (C-B2), dashboards nested under `jobs` (C-B1/C-B2), the pipeline catalog nested deeper (C-B4), `base_parameters` outside `notebook_task` (C-B4), a misplaced `lookup` (C-B3), and a helper-level case. The staged snippet and the repository bundle still pass. |
| codex W2, T030 dependency | fixed | tasks.md: E5 (T030) depends on the build workspace and the first normalised export from E2, not T023. T030 compares with that saved E2 copy, writes the repeat export to a second scratch path and keeps the first copy separate. |
| codex W3, evidence wording (T032/T034) | fixed | Checklist D2 and run sheet D2 record only yes/no for the warehouse, never a name or id. Run sheet V4 and checklist V4 require evidence from the trusted CI log that the dashboard resource loaded and the `warehouse_id` lookup resolved, recorded as outcomes only. |
| claude W1, option B C-D4 banner trap | fixed | Option B notes that the F6 "Stock page" banner falls into dataset 10's split block and that C-D4 scans comments for `silver_inventory`, which stays forbidden but is no longer "planned only". Run sheet B2 and checklist B2 say to paste each query from `SELECT` to its `;` only. |
| claude W2, option A README passages | fixed | Option A, run sheet L4 and `readme-landing-edits.md` say that L4 first copies F8's own README passages (the edit-loop block and the last "Tested so far" sentence) unchanged from the working-tree README into the A-tree README, then applies the landing edits. Those edits remove the Status sentence, replace the Open point paragraph with the decision and replace the Tested-so-far sentence. |
| claude W3, U6 missing E3 | fixed | See codex B5: run sheet U6 now runs E2 and E3, like the checklist. |
| claude W4, stale Execution notes | fixed | tasks.md marks the "47 passed", the T039 "final" and the T042 Windows-only bullets as superseded. |

Repair commands (interpreter `../work/f3-dev/Scripts/python.exe`, from the repository root):

| Command | Result |
| --- | --- |
| `python -m pytest -q specs/007-dashboard-as-code/operator/selftest` | 114 passed (21 failed, 93 passed before the validator fixes) |
| `python -m pytest -q specs/007-dashboard-as-code/operator/test_dashboard_definition.py` (current tree) | 13 failed (expected: no file, no entry, eleven datasets) |
| same module in a temp copy with the HEAD SQL file, the current `databricks.yml` and no definition | 12 failed, 1 passed (splitter self-test passes) |
| `ruff check .` | All checks passed |
| `sqlfluff lint src` | no violations |
| `sqlfluff lint specs/007-dashboard-as-code/operator/verify_prerequisites.sql` | no violations |
| `python -m pytest -q --durations=5 --cov` | 510 passed, coverage 100% |

The first full run also gave 510 passed and 100% coverage, but took 2 h 44 min. One fixture setup, `tests/test_notebook_b2b.py::test_full_run_writes_retail_and_b2b_rows_in_one_write` (F5), stalled for 9771 s. Run alone it takes 2.9 s. No module under `tests/` imports any F8 file, and this round changed only files under `specs/007-dashboard-as-code/`, so the stall did not come from a round-2 loop. The rerun under `timeout 3000` with `-o faulthandler_timeout=300` took 63 s: 510 passed, 100% coverage, no faulthandler dump.

Files changed in this round: `operator/test_dashboard_definition.py`, `operator/dashboard_tool.py`, `operator/selftest/test_validators_on_synthetic_fixtures.py`, `operator/README.md`, `operator/readme-landing-edits.md`, `contracts/operator-checklist.md`, `tasks.md` (T023/T029/T030 text, the dependency line and Execution notes; no tick changed), and this report. Not changed: `databricks.yml`, `src/`, `tests/`, `README.md`, any F1–F6 file or test, `.github/`, the archived reviews. Tasks ticked: still 20 of 42.
