# Implement review (offline, preliminary) — claude — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
This review covers the uncommitted F5 working-tree changes on `nsandrin-clean`: `src/forecast_lib.py`, `src/04_demand_forecast.py`, `src/03_dashboard_queries.sql`, `genie/genie_space_setup.md`, `odoo/seed_odoo_crm.py`, the new `tests/test_b2b.py` and `tests/odoo/test_seed_b2b.py`, tasks.md, implementation-report.md and verification/*. The F5 library and seed code match the contracts, and the 29 ticked tasks are supported by the code. Offline checks reproduce the report: `ruff check .` passes, `sqlfluff lint src` passes, and pytest gives 388 passed (58 of them F5). There is one blocking finding: the notebook now reads CRM gold columns that do not exist until the G0/G1-gated T032 lands. Because the F4 changes share this file and this working tree, the tree as a whole cannot be deployed or operator-verified for F4 either. That breaks F4 and the scheduled job.

## Findings
- category: correctness
  severity: blocking
  detail: `src/04_demand_forecast.py:77-82` (T021) selects `b2b_category`, `contract_start_date`, `contract_end_date` and `active` from `gold_crm_opportunities`. None of these columns exists in the current gold view (`src/pipeline/crm_pipeline.sql:688-721` ends at `o.lost_reason`). They arrive only with T032, which is blocked by G0 and G1. The bundle job runs this notebook after the pipeline refresh (`databricks.yml:38-42`), so deploying the current tree makes `demand_forecast` fail with an analysis error at load time. That happens before the backtest, and every run then fails. The tree is shared with the uncommitted F4 changes in the same file, so the F4 operator checks (specs/004 tasks T033–T044, which run this notebook on Databricks) cannot run from it. Neither can the F5 baseline T006 "as deployed before F5". Datasets 5 and 6 have the same ordering hazard: `src/03_dashboard_queries.sql:99,110,132` filter on `demand_type`, which an F4-only table does not have. implementation-report.md says "the live run ... needs the T032 columns", but it records no deploy-order rule and no F4 impact. Two possible fixes: guard the read (if the gold columns are missing, log zero contracts and write retail rows only, in line with FR-016's "no usable contract → retail only"), or record an explicit rule that F4 is deployed and verified from an F4-only snapshot and that no F5 notebook or SQL is deployed until T032 is live.
- category: drift
  severity: warn
  detail: T021, T022 and T038 are ticked while G1 is pending. tasks.md:281 ("If G1 fails: only US1 and US3 library tasks (T010–T020, T035–T037) continue ... the notebook's live read ... wait") treats the notebook read as G1-dependent. The offline ticks are allowed by T021's own note ("The live read of the new columns depends on T033 being deployed"). But implementation-report.md:114 contradicts itself: it says "US2 and the notebook's live read wait for that decision" and then "The library and notebook need no change in either case". Under the R4 fallback, the category comes from a tag and there are no date fields, so the `select` in `src/04_demand_forecast.py:77-82` would change. The report should say that T021/T038 may need rework if G1 is refused.
- category: test-coverage
  severity: warn
  detail: No in-repo test exercises the notebook behaviour that T021, T022 and T038 assert. These are: the B2B step running before any registration (FR-016); `demand_type` inserted right after `region` (`src/04_demand_forecast.py:306`); one write of the concatenated frame with NaN `discount_pct` turned to NULL (`:314-320`); the `b2b_*` param and metric names; and the `b2b_actuals_note` tag. The only evidence is a scratch harness outside the repository (`../work/f5/run_notebook.py`, `../work/f5/ds56.py`, implementation-report.md:63,70), which CI and other reviewers cannot rerun. This matches the F4 practice, so it is a warn and not blocking. Until the operator runs V-F1/V-F2, these behaviours are verified only by inspection and by that harness.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS (forecast-lib, gold-demand-forecast, mlflow-tracking, consumers and the seed part of odoo.md were checked; the table comment drops the quotes around `'retail'`/`'b2b'` so the SQL string literal stays valid, which the contract's "wording may change" allows)
- No secret leakage in code or logs: PASS (`--fields-only` prints field ids, `odoo.url` and `odoo.db` only; no opportunity id or customer field reaches a table or a log line; the verification templates say credentials stay in the shell)
- Blocking tasks have corresponding tests: PASS for the library and seed tasks (T005, T007/T008, T010–T020, T035–T037); the notebook tasks rely on the out-of-repo harness (warn above)

## Checks run (offline, ../work/f3-dev/Scripts/python.exe)
- `ruff check .`: All checks passed!
- `sqlfluff lint src`: All Finished! (no findings)
- `pytest -q`: 388 passed in 36.07 s; `pytest tests/test_b2b.py tests/odoo/test_seed_b2b.py -q`: 58 passed in 1.84 s
- An ad-hoc probe (temporary script, deleted) checked `prepare_contracts` with Spark-like inputs: Python `date` objects, `None` in `active`, a missing store and a NULL value. Counts summed correctly (`no_store` 1, `no_value` 1, `used` 1, `start_defaulted` 1), effective dates came out as datetime64, and the result was 28 rows of 48.4 units (3000 / 2 / 31).

## Other observations (no finding)
- Library (`src/forecast_lib.py:219-408`): this part is appended only. `FEATURES`, `NUMERIC`, `CATEGORICAL`, `DEFAULT_PARAMS` and the `train_*` functions are untouched, and T010's literal test pins them. The exclusion order, the counts invariant, start default and clamp, open-ended end, units summed before rounding, the empty-frame dtypes, and `without_contracts` with == without by construction all match contracts/forecast-lib.md and Deviation D1.
- F4 regression offline: retail `forecast_units`, p10/p90, the F4 metrics and the F4 notebook order (aliases moved after registration, table written after aliases) are unchanged. The B2B step runs before the backtest. F4 tests pass unchanged.
- No live result is invented. Every row in verification/odoo-run.md and verification/databricks-run.md reads "pending operator", and the smoke numbers in the report are labelled as fixture numbers, not Databricks results.
- Genie now has 11 sample questions, which matches consumers.md with F4. The README still shows the old count until T044, which is gated.

## Pending work
- G0 (T001): F3 is not committed or merged. No F3 baseline SHA or `crm_pipeline_pre_f3.sql` hash is recorded. This blocks T026–T029, T031–T034 and T046, and every README task: T023, T034, T039, T044 and T055.
- G1 (T009, operator): the V-O1 spike on a local Odoo 19 has not run. The view xpath `//sheet/group[1]` position `before` (`odoo/seed_odoo_crm.py:82`) is unverified. This blocks T024, T025, T030–T033, the live parts of T021/T038, and T047–T054.
- G2 (T003): all four clarify defaults (R1, R9, R3, R2) are recorded as `open`. A reversal sends the work back to `/speckit-plan` with the rework scope in plan.md.
- Deviation D1 (the `with_contracts` group definition) is open for operator confirmation. spec.md FR-018 and SC-002 are not reworded.
- US2 offline tasks are not written yet: T024 (seed contract-date tests), T025 (extractor preflight), T026–T028 (harness columns, `outputs()` projection, column guard), T029 (pipeline test run), T030 (seed dates and S07 carve-out), T031 (extractor fields and `MissingOdooFields`), T032 (CRM pipeline columns), T033 (US2 test run).
- README: T023, T034, T039, T044 and T055 (backtest numbers after T050).
- Scope check: T046.
- Operator Databricks: T006 (baseline, which needs a pre-F5 deploy; see the blocking finding), T050 (V-F1/V-F2), T051 (V-F3), T052 (V-F4), T054 (V-C1), T056 (V-D1).
- Operator Odoo: T047 (V-O1 final and V-O2), T048 (V-O3), T049 (V-O4), T053 (V-O5).
- Before deploying: fix the blocking finding (guard the gold read, or record a deploy-order rule that keeps F4 verification and the T006 baseline possible).
- `.specify/memory/constitution.md` is still an unapproved template. The plan's Constitution Check must be re-run once a constitution is ratified.
