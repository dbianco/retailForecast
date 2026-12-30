# Offline implement review — claude — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
I reviewed the offline F8 work on `nsandrin-clean` (HEAD `00f619b` plus uncommitted F2–F6 work): README.md (F8 parts), tasks.md, contracts/operator-checklist.md, quickstart.md, implementation-report.md and everything under `operator/`. Nothing was invented. No definition file, export or CI/live result exists or is claimed, and the staged validators enforce C-D1–C-D8 and C-B1–C-B4 correctly in substance. The main problem is the conflict analysis: it understates what option A costs. Landing the HEAD datasets 5/6 without dataset 11 breaks six F5/F6 tests, not the single F6 fixture test it names.

## Offline checks run (interpreter `../work/f3-dev/Scripts/python.exe`)
- `pytest -q specs/007-dashboard-as-code/operator/selftest`: 47 passed.
- `pytest -q specs/007-dashboard-as-code/operator/test_dashboard_definition.py` on the current tree: 13 failed and none skipped, as the report states (splitter on dataset 11, C-D1–C-D8 on the missing file, C-B1–C-B4 on the missing entry).
- `dashboard_tool.py split src/03_dashboard_queries.sql`: eleven names; the last is `stock_cover_watchlist`.
- `dashboard_tool.py apply-bundle databricks.yml <tmp>`: the diff shows only the two insertions (the `variables:` block after `bundle:`, and `dashboards:` after the F6 `refresh_stock_cover` task inside `resources:`). C-B2, C-B3 and C-B4 return no problems on the merged text.
- Option A simulation in a temp copy of the repo outside Git, with `src/03_dashboard_queries.sql` replaced by `git show HEAD:` and nothing in the repo changed: `pytest tests/pipeline/test_stock_cover_alert.py tests/test_notebook_b2b.py` gave **6 failed, 24 passed**.
- Probes: a canonical file with CRLF line endings passes `check_cd8`. `HTTPS://` and a bare 16-hex id inside the JSON pass `check_cd7`. `WORKSPACE.RETAIL_DEMO.t` is caught by the three-part rule.

## Findings
- category: correctness
  severity: blocking
  detail: The conflict analysis and the option A description are incomplete. `implementation-report.md:86` and `operator/README.md:32` name only `test_datasets_1_to_10_are_unchanged` and attribute that failure to the dataset 1/9 comment rewording. `operator/readme-landing-edits.md:9` says landing needs only "update the fixture's two comment lines … or land F8's rewording before F6 is committed". Under option A (`operator/README.md:38`, `implementation-report.md:94`) the SQL file goes back to the HEAD datasets 5/6 and drops dataset 11. In the working tree that fails six tests. Three are F6: `tests/pipeline/test_stock_cover_alert.py::test_dataset_11_orders_by_cover_with_undefined_last`, `::test_dataset_11_text` and `::test_datasets_1_to_10_are_unchanged`. The last fails on more than the comments, because the fixture `tests/pipeline/fixtures/dashboard_queries_pre_f6.sql` itself carries the F4/F5 dataset 5/6 text: 10 matches for `forecast_p10`/`demand_type`. Three are F5: `tests/test_notebook_b2b.py::test_dashboard_datasets_with_b2b_rows`, `::test_dashboard_datasets_after_a_skipped_b2b_step` and `::test_dashboard_datasets_5_and_6_state_the_demand_type_dependency`. So run-sheet step L5 (`operator/README.md:68`, full suite green) cannot pass under option A while those untracked F5/F6 tests sit in the working tree. Option A in practice means landing F8 from a tree without the F4–F6 SQL and test changes, then re-exporting the dashboard through the edit loop before F5 and F6 can be committed. The coordinator needs that cost stated before choosing A or B.
- category: correctness
  severity: warn
  detail: C-D8 does not check bytes, so the CRLF reasoning is wrong. Contract C-D8 (`contracts/dashboard-definition.md`) and T009 say "its bytes equal json.dumps(...) + "\n"". `operator/test_dashboard_definition.py:83` reads the file with universal newlines, so `check_cd8` (`:225-227`) never sees CRLF. A selftest pins this on purpose (`operator/selftest/test_validators_on_synthetic_fixtures.py:247-251`), and my probe confirmed a CRLF file passes. The repo has no `.gitattributes`. A Windows operator with `core.autocrlf=false` who uses `json.tool` would commit CRLF bytes and the test would stay green. `implementation-report.md:78` ("which would fail C-D8"), `quickstart.md:54`, `operator/README.md:57,102` and README.md:206 justify the Windows normalise route with that false claim. Either read bytes (`newline=""`) and reject CRLF in the C-D8 check, or add a `.gitattributes` rule (`*.lvdash.json text eol=lf`) in the landing change and correct the wording.
- category: drift
  severity: warn
  detail: The staged test module points at files that do not exist. `operator/test_dashboard_definition.py:10` names `check_definition.py`, and the C-D8 failure message at `:227` says "run normalise_definition.py". The real tool is `operator/dashboard_tool.py normalise`. This module is copied unchanged to `tests/` at L3, so the wrong hint would ship.
- category: correctness
  severity: warn
  detail: C-D7 and C-B3 are narrower than their contracts. `check_cd7` (`operator/test_dashboard_definition.py:213-222`) matches case-sensitively: `HTTPS://…` passes, against contract C-D7 "no https:// URL". C-B3 says "no literal id appears in databricks.yml **or the JSON**", but the 16-hex check (`:326-328`, `_HEX16` lowercase only) runs only on `databricks.yml`. A bare warehouse id inside the JSON that is not under a `warehouse_id`/`warehouseId` key goes undetected (probe confirmed). Low risk for a real export, but a gap against the contract.
- category: drift
  severity: warn
  detail: The run sheet references a later step. E4 pre-landing (`operator/README.md:58`) needs `--bundle <merged databricks.yml from L2>`, but L2 (`:65`) comes later in the order. Say that E4 runs `apply-bundle databricks.yml <tmp>` to a scratch file first, or drop `--bundle` from E4 and leave C-B to L5.
- category: drift
  severity: warn
  detail: The checklist and the run sheet give different E2 commands. `contracts/operator-checklist.md:25` (E2) still says only `python -m json.tool --indent 2 --no-ensure-ascii <file> <tmp>`, with no Windows note and no `--strip-location-keys`. The run sheet (`operator/README.md:57`) and quickstart (`quickstart.md:54`) say to use `dashboard_tool.py normalise` on Windows. The checklist is the contract the operator records against (C-O). Align its E2 row, or point it at the run sheet.
- category: drift
  severity: warn
  detail: Ticked tasks name a file path that does not exist. T004, T005 and T007–T010 (`tasks.md`) are ticked for `tests/test_dashboard_definition.py`, which does not exist; the work is in the staged `operator/test_dashboard_definition.py`. This is disclosed in the Execution notes ("Staging instead of `tests/`") and follows the landing-order invariant, so it is not a fabricated tick. The ticks are still true only for the staged copy until L3.
- category: test-coverage
  severity: warn
  detail: T006/T011 stay unticked, and the splitter self-test (`operator/test_dashboard_definition.py:358-361`) fails on the current tree. This is correctly reported, not hidden. Note that under option B the self-test, `EXPECTED_NAMES`, `EXPECTED_PAGES` and the `stock_cover_watchlist`/`gold_stock_cover`/`demand_type`/`forecast_p10`/`forecast_p90` entries in `FORBIDDEN_PLANNED` (`:33-58`) must all change together with the contracts. The report's option B text does not list the test constants explicitly.
- category: correctness
  severity: warn
  detail: README edit-loop step 3 (README.md:206) gives `python -m json.tool --indent 2 --no-ensure-ascii` with no input or output file. Run as written, it reads stdin and writes to stdout and does not normalise the file. Give the `<file> <tmp>` form as in the checklist, or point straight to `dashboard_tool.py normalise <file> <tmp> --strip-location-keys`.

## What I checked and found sound
- No invented artifacts. `src/dashboards/` does not exist. No `.lvdash.json` file exists anywhere. The selftest builds every fixture in pytest `tmp_path`, labels it `SYNTHETIC TEST FIXTURE`, and writes nothing into the repo. The checklist results table has every step B1–V6 `pending` with a reason. README "Tested so far" (README.md:310) claims no export, deploy or CI result.
- The validators match the contracts in substance. C-D2 checks the count and the exact multiset of names, so duplicates are caught. C-D3 uses the four contract normalisation steps on both sides and has a `queryLines` fallback. C-D4 catches the fixed location, three-part names (function calls excluded) and the Part B names, case-insensitively. C-D6 maps widget `datasetName` through `datasets[].name` (tasks-review warning 2). C-B1–C-B4 do text-based YAML block extraction with no library, and C-B4 compares against the pipeline literals and the `demand_forecast` `base_parameters`. `load_definition` fails and never skips.
- `apply-bundle` only inserts lines (C-B5), refuses a second application, and keeps CRLF/LF line endings as found. The snippet matches the contract C-B intended shape exactly.
- `verify_prerequisites.sql` is read-only. Its object list matches data-model Part A, and its status values (`pending`, `lost`) match `src/03_dashboard_queries.sql:159,198`. It states that the location must be edited if overridden.
- Security: no secrets, workspace URLs, user names, e-mail addresses or warehouse ids in any F8 file. The only matches are the deliberate synthetic break values in the selftest and the rule patterns. The tool never contacts a workspace.
- Scope: F8 made no change to `databricks.yml`, `src/03_dashboard_queries.sql` or `.github/`. Their current diffs against HEAD are the F4–F6 edits the report describes. I spot-checked the F6 `refresh_stock_cover` task in `databricks.yml`.

## Checklist
- Tasks completed match tasks.md ticks: PASS (ticks for T004–T005/T007–T010 refer to the staged copy, which is disclosed)
- Contracts honoured (CLI, events, data): FAIL (C-D8 byte rule not enforced for line endings; C-D7/C-B3 narrower than written)
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS (the staged module covers every [test] rule; the selftest proves each deliberate break)

## Pending work
- **Coordinator decision on the cross-feature conflict (A or B)**, made with the corrected cost of option A: six F5/F6 tests (three in `test_stock_cover_alert.py`, three in `test_notebook_b2b.py`) and the F6 fixture's datasets 5/6, not only its comment lines. Under B: amend F8 spec, plan, tasks, contracts C-D2/C-D4/C-D6 and the staged test constants.
- **Workspace stage B (B1–B4)**: build the draft with ten datasets on three pages (or the decided shape), with on-page filters.
- **Stage E**: E1 export with `databricks bundle generate dashboard`, E2/E3 normalise and strip, E4 offline checks on the real file, E5 second export and byte comparison, E6 change-set review.
- **Landing L1–L6**: SQL file in the decided state with the dataset 1/9 rewordings (T014/T015), F6 fixture handling, `apply-bundle` (T012/T013), copy the test module to `tests/` (closes T006/T011), README landing edits (T016–T018), 13 passed plus the deliberate breaks (T021, T026), full suite, commit and PR (T022).
- **Stage D (D1–D8, T023/T024)**: clean-workspace validate (proves CLI 1.32.0 accepts `dataset_catalog`/`dataset_schema`), deploy before tables, location probe, pipeline, metric view, forecast-missing check, forecast.
- **Stage U (U1–U6, T029)**: LIMIT 3 round trip and the remote-edit guard.
- **Stage V (V1–V6, T025, T032, T033, T037)**: rendering per page, B2B evidence, location; CI V4/V5 need `DATABRICKS_HOST`/`DATABRICKS_TOKEN` and a "Serverless Starter Warehouse" in the CI workspace; README walk-through by a new developer.
- **Offline fixes before landing** (warn findings above): C-D8 line-ending enforcement or `.gitattributes`, stale file names in the test module, the C-D7 case and JSON hex-id gaps, the E4/L2 order in the run sheet, the checklist E2 row, and the README `json.tool` command.
