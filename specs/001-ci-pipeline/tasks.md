---

description: "Task list for F1: CI pipeline — tests, linting and bundle validation"
---

# Tasks: CI pipeline — tests, linting and bundle validation

**Input**: Design documents from `specs/001-ci-pipeline/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/ci-checks.md, quickstart.md

**Tests**: Requested. The feature *is* a test suite (FR-002 to FR-007, SC-006), so test files are the main deliverable of US1, and the mutation checks in quickstart §3 prove each test fails when its rule is broken.

**Organization**: Tasks are grouped by user story. Starting point is commit `caf26d8`, which already has `.github/workflows/ci.yml`, `pyproject.toml`, `requirements-lint.txt`, `requirements-test.txt`, `tests/test_forecast.py` and `tests/test_generator.py`; tasks say whether each file is kept, edited or new (see plan.md "Source Code").

**Hard constraints for every task**: no runtime behaviour change in `src/` (FR-013); no credential in any file or log (FR-009); trigger is `pull_request`, never `pull_request_target`; tests never write to `data/`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: US1 tests, US2 lint, US3 bundle validation, US4 merge gate

## Path Conventions

Single project at the repository root: runtime code in `src/`, tests in `tests/`, CI in `.github/workflows/ci.yml`, tool config in `pyproject.toml`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirm the starting point and the pinned toolchain.

- [X] T001 Confirm the `caf26d8` baseline files exist and are unchanged on the branch (`.github/workflows/ci.yml`, `pyproject.toml`, `requirements-lint.txt`, `requirements-test.txt`, `tests/test_forecast.py`, `tests/test_generator.py`), that `git diff caf26d8 -- src/` is empty, and that `git show caf26d8 -- src/` changes only whitespace (`FROM STREAM(bronze_sales);` → `FROM STREAM (bronze_sales);` in `src/pipeline/retail_pipeline.sql`) (FR-013)
  - Evidence: `git diff --stat caf26d8 -- .github pyproject.toml requirements-lint.txt requirements-test.txt tests src` printed nothing before the edits (exit 0); `git show caf26d8 -- src/` shows the single `-FROM STREAM(bronze_sales);` / `+FROM STREAM (bronze_sales);` pair.
- [X] T002 [P] Keep `requirements-test.txt` (numpy 2.0.2, pandas 2.3.3, scikit-learn 1.6.1, pytest 9.2.0) and `requirements-lint.txt` (ruff 0.17.8, sqlfluff 4.6.1) exactly pinned per research R3; create a Python 3.11 venv and install both files to confirm they resolve
  - Evidence: venv `../work/ci311` (uv, CPython 3.11.18) reports numpy 2.0.2, pandas 2.3.3, scikit-learn 1.6.1, pytest 9.2.0, `ruff 0.17.8`, `sqlfluff, version 4.6.1`, matching both files.
- [X] T003 [P] Ensure `__pycache__/` and `.venv/` are listed in `.gitignore` so `src/__pycache__/` and `tests/__pycache__/` are never committed (create `.gitignore` entries if missing)
  - Evidence: already present; `git check-ignore -v src/__pycache__/x.pyc tests/__pycache__/x.pyc .venv/x` matches `.gitignore:27:__pycache__/` and `.gitignore:29:.venv/`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The workflow skeleton and docs file that every check and story builds on.

**⚠️ CRITICAL**: Complete before story phases, because all stories edit `.github/workflows/ci.yml` and `CONTRIBUTING.md`.

- [X] T004 Edit the workflow header in `.github/workflows/ci.yml` per contracts/ci-checks.md "Workflow" and `data-model.md` §3 `Check.trigger`: `on.pull_request` with `branches: [main]` and `types: [opened, synchronize, reopened]`, plus `workflow_dispatch`; remove the extra PR branches (`dbianco`, `nsandrin-clean`) (research R1). **Override (coordinator)**: keep a `push` trigger on `main` and `nsandrin-clean` so lint and test also run on direct pushes; `lint`/`test` read no secrets, and `bundle-validate` treats `push` and `workflow_dispatch` as trusted (write access needed). Contract and data-model trigger rows updated to match
- [X] T005 Add a workflow-level `concurrency` block to `.github/workflows/ci.yml` with `group: ci-${{ github.event.pull_request.number || github.ref }}` and `cancel-in-progress: true`; keep workflow-level `permissions: contents: read` and the comment that job names are the required checks (`data-model.md` §3 `Check.name`, `Check.result`)
- [X] T006 Create `CONTRIBUTING.md` at the repository root with empty section headings to be filled by story tasks: "Local setup", "Checks run on every pull request", "Bundle validation secrets", "Branch protection on main"

**Checkpoint**: Workflow triggers on PRs into `main`, pushes to `main`/`nsandrin-clean`, and manual dispatch; story work can begin.

---

## Phase 3: User Story 1 - Automatic correctness checks on every pull request (Priority: P1) 🎯 MVP

**Goal**: A `test` check runs pytest on every PR, covering the 28-day look-back, WAPE/bias, panel zero-fill/empty horizon and the generator's row counts, bad rows and reproducibility.

**Independent Test**: `python -m pytest -q --durations=5` passes locally in under 60 s and leaves `data/` untouched; each mutation in quickstart §3 makes the named test fail; a no-op PR shows `test` green and a PR that adds `21` to `LAGS` shows `test` red naming the failing test.

### Fixture dataset (FR-007)

- [X] T007 [P] [US1] Create `tests/fixtures/stores.csv` with the 2 rows defined in `data-model.md` §1 `stores.store_id`, `stores.region`, `stores.store_format`
- [X] T008 [P] [US1] Create `tests/fixtures/products.csv` with the 3 rows defined in `data-model.md` §1 `products.product_id`, `products.category`
- [X] T009 [P] [US1] Create `tests/fixtures/promotions.csv` as header only, with the columns listed in `data-model.md` §1 `promotions.csv`
- [X] T010 [P] [US1] Generate `tests/fixtures/sales.csv` (sorted by `sale_date, store_id, product_id`, committed as plain CSV) following `data-model.md` §1 `sales.sale_date`, `sales.store_id`, `sales.product_id`, `sales.units_sold` and the four "Deliberate gaps"; it must satisfy the §1 "Validation rules" (no duplicate key, no nulls, global last sale date 2025-04-30). Write it with a one-off script that is not committed, then verify the row count by hand: 5 pairs × 120 days − 5 (2025-03-02) − 3 (`S1/P2` gap) − 10 (`S2/P1` tail) = 582 rows

### Test infrastructure

- [X] T011 [US1] Create `tests/conftest.py` with session-scoped fixtures that read `tests/fixtures/*.csv` (parse `sale_date`, `start_date`, `end_date` as dates; IDs as strings) and return `forecast_lib.build_panel(...)` with the default `end_date`, plus a fixture that returns `forecast_lib.add_features(panel)`; resolve paths relative to `conftest.py` so tests run from any directory (depends on T007–T010)
  - Evidence: `tests/conftest.py` provides session fixtures `fixture_tables`, `panel`, `features`; used by all 18 tests in `tests/test_forecast.py`, which pass.

### Forecast library tests (FR-002, FR-003, FR-004)

- [X] T012 [US1] Rewrite the panel test in `tests/test_forecast.py` to use the conftest fixture and assert every row of the "Expected `build_panel` output" table in `data-model.md` §1: date range 2025-01-01…2025-05-28, 888 rows unique on `(store_id, product_id, sale_date)`, 720 history rows all non-null, exactly 138 history cells with `units_sold == 0` (and spot-check each gap from the "Deliberate gaps" table, including all 120 days of `S2/P3` and `S2/P1` 04-21…04-30), and 168 forecast rows all NaN
- [X] T013 [US1] Rewrite the look-back test in `tests/test_forecast.py` per research R5 and `data-model.md` §1 "Expected feature values": assert `HORIZON == 28` and `min(LAGS) >= 28`; assert `lag_28` for `S1/P1` is 92 on 2025-04-30 and 120 on 2025-05-28; parametrise a perturbation test over 2025-01-29, 2025-04-30 and 2025-05-28 that overwrites every `units_sold` in `(D − 28 days, D]` with a sentinel, recomputes `add_features`, and asserts all `FEATURES` for day `D` are unchanged (use `pd.testing` with NaN-equal comparison)
- [X] T014 [US1] Rewrite the metrics tests in `tests/test_forecast.py` as one parametrised test over the five rows of the "WAPE and bias cases" table in `data-model.md` §1 (use `pytest.approx` for finite values, `math.isinf`/`math.isnan` for the zero-actuals rows, and `pytest.warns(RuntimeWarning)` for both zero-actuals rows); include an explicit sign assertion for the over- and under-forecast rows; do not change `wape` or `bias` in `src/forecast_lib.py` (FR-013)

### Generator tests (FR-005, FR-006)

- [X] T015 [P] [US1] Update `tests/test_generator.py` per research R7 and `data-model.md` §2: run `src/01_generate_data.py <tmp_path>/run_a` and `<tmp_path>/run_b` via `subprocess.run([sys.executable, ...], cwd=tmp_path, check=True)` (module-scoped fixture so the generator runs only twice); assert 26 CSV files with identical relative paths and byte-identical contents; assert 12 stores, 40 products, 192 promotions, 23 `sales/sales_YYYY_MM.csv` files (2025-01 … 2026-11), **each with days-in-month × 12 × 40 rows** (tasks-review warning, FR-005), and 335,520 sales rows in total; assert 167 rows with null `store_id`, 168 with `units_sold < 0`, 335 in total and no row in both sets; assert `data/` has no modified files afterwards (compare mtimes or `git status --porcelain data/` before and after)

### CI job

- [X] T016 [US1] Edit the `test` job in `.github/workflows/ci.yml` per contracts/ci-checks.md "Check `test`" and `data-model.md` §3 `Check.name`, `Check.timeout`: add `name: test`, add `# v7.0.1` / `# v7.1.0` SHA version comments on `actions/checkout` and `actions/setup-python`, change the command to `python -m pytest -q --durations=5`, and keep `timeout-minutes: 1` on the pytest step and `timeout-minutes: 5` on the job

### Validation

- [X] T017 [US1] Run quickstart §2 locally (`python -m pytest -q --durations=5`), record the total time and the `test_generator` duration for the PR description, and confirm `git status` shows nothing under `data/`; if the total exceeds 45 s, apply the research R7 fallback (mark the generator test `@pytest.mark.slow`, register the marker in `pyproject.toml`, exclude it from `test`, and add a `test-generator` job in `.github/workflows/ci.yml`; if so, also update contracts/ci-checks.md, data-model §3 `Check.name`, CONTRIBUTING (T030), the protection rule (T031) and T037)
  - Evidence: `../work/ci311/Scripts/python.exe -m pytest -q --durations=5` → `29 passed in 4.64s`; slowest is `4.12s setup tests/test_generator.py::test_runs_are_byte_identical` (both generator runs). Under 45 s, so no fallback. `git status --porcelain data/` identical before and after.
- [X] T018 [US1] Run every mutation in quickstart §3 against `src/forecast_lib.py` and `src/01_generate_data.py`, confirm the named test fails each time, then revert with `git checkout src/forecast_lib.py src/01_generate_data.py`; record the results table for the PR description (SC-006)
  - Evidence (each run `python -m pytest -q`, then `git checkout src/forecast_lib.py src/01_generate_data.py`; `git status --short src` clean afterwards):

    | Mutation | Failing tests |
    | --- | --- |
    | `LAGS = [21, 28, …]` | `test_lags_never_look_inside_horizon`, `test_features_ignore_last_28_days[×3]` |
    | `g.shift(7)` | `test_features_ignore_last_28_days[×3]` |
    | `wape` ÷ `len(actual)` | `test_wape_and_bias[×4]` |
    | `bias` = `actual - forecast` | `test_wape_and_bias[×3]` |
    | delete zero-fill | `test_panel_deliberate_gaps_are_zero[×7]` + history count tests (9 failed) |
    | zero-fill all rows | `test_panel_forecast_days_are_empty` |
    | `default_rng()` unseeded | `test_runs_are_byte_identical` |
    | `n * 0.002` | `test_exactly_335_bad_rows` |

**Checkpoint**: `test` check is complete and independently demonstrable.

---

## Phase 4: User Story 2 - Consistent code style and SQL hygiene (Priority: P2)

**Goal**: A `lint` check runs ruff and sqlfluff (Databricks dialect) with committed config and fails with file and line.

**Independent Test**: `ruff check .` and `sqlfluff lint src` exit 0 on the branch; adding an unused import to `src/forecast_lib.py` or `src/broken.sql` with `SELEC 1 FROM;` makes `lint` fail with the file and line (quickstart §5).

- [X] T019 [P] [US2] Edit `[tool.sqlfluff.core]` in `pyproject.toml` to add `templater = "raw"` explicitly (research R9); keep `dialect = "databricks"`, `rules = "LT01,LT02"`, `large_file_skip_byte_limit = 0`
- [X] T020 [P] [US2] Edit `[tool.ruff.lint.per-file-ignores]` in `pyproject.toml` to put a one-line "why" comment above each entry (`src/01_generate_data.py` F841, `src/04_demand_forecast.py` F401/E402, `src/forecast_lib.py` E741), each saying it is kept to avoid touching runtime code (research R8, FR-013); do not add new ignores without the same justification
- [X] T021 [US2] Edit the `lint` job in `.github/workflows/ci.yml` per contracts/ci-checks.md "Check `lint`": ensure both `ruff check .` and `sqlfluff lint src` run even if the first fails (put them in one step with `set +e`-style status collection, or add `if: ${{ !cancelled() }}` to the sqlfluff step) so the job reports every finding and fails if either fails; keep `name: lint`, the SHA comments and `timeout-minutes: 5` (`data-model.md` §3 `Check.name`, `Check.timeout`)
- [X] T022 [US2] Run quickstart §1 locally (`ruff check .` and `sqlfluff lint src`) and confirm both exit 0; fix any finding only with a behaviour-preserving change, or a documented ignore (FR-013)
  - Evidence: `ruff check .` → `All checks passed!` (exit 0); `sqlfluff lint src` → `All Finished!` (exit 0).
- [X] T023 [US2] Run quickstart §5 locally (temporary unused import in `src/forecast_lib.py`, temporary `src/broken.sql` with `SELEC 1 FROM;`), confirm ruff reports `src/forecast_lib.py:<line>:<col>: F401` and sqlfluff reports a parse error with the line for `src/broken.sql`, then revert both
  - Evidence: `src\forecast_lib.py:10:8: F401 [*] \`os\` imported but unused` (ruff exit 1); `== [src\broken.sql] FAIL` / `L:   1 | P:   1 |  PRS | … unparsable section` (sqlfluff exit 1); both reverted, `git status --short src` clean.

**Checkpoint**: `lint` check is complete and independently demonstrable.

---

## Phase 5: User Story 3 - Deployment configuration is validated before merge (Priority: P2)

**Goal**: A `bundle-validate` check runs on every PR, validates the bundle with repository secrets on trusted PRs, and fails with a clear message on fork/bot PRs or missing credentials — never skipped.

**Independent Test**: With secrets set, a trusted PR passes `bundle-validate`; pointing `databricks.yml` at a non-existent SQL file fails it; deleting the secret fails it with "Bundle validation credentials are missing"; logs show only `***` (quickstart §6).

- [X] T024 [US3] Rewrite the `bundle-validate` job in `.github/workflows/ci.yml` per contracts/ci-checks.md "Check `bundle-validate`" and research R10/R12: add `name: bundle-validate`; remove the job-level `if` and `environment: databricks-validate`; keep `actions/checkout` with `persist-credentials: false` and add `# v7.0.1`; keep `databricks/setup-cli` pinned by SHA with `version: 1.32.0` and add its version comment; keep `timeout-minutes: 5` (`data-model.md` §3 `Check.name`, `Check.timeout`)
- [X] T025 [US3] After checkout, reject fork PRs, PRs whose author type is Bot and any event whose actor ends in [bot]. Pass event values through step environment variables. Report the contract error in the step summary and log and exit 1 before credential access. Human pushes to main and nsandrin-clean and authorized human manual runs are trusted.
  - Evidence: the step script extracted from the YAML and run with bash: `pull_request` same repo → exit 0; fork head → exit 1 with the contract message; `dependabot[bot]` → exit 1; `push` / `workflow_dispatch` by a user → exit 0; `github-actions[bot]` push → exit 1.
- [X] T026 [US3] Add the credential-guard step in the `bundle-validate` job in `.github/workflows/ci.yml` with `DATABRICKS_HOST: ${{ secrets.DATABRICKS_HOST }}` and `DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}` as step `env` only (`data-model.md` §4 `DATABRICKS_HOST`, `DATABRICKS_TOKEN`); if either is empty, print `::error::Bundle validation credentials are missing: set repository secrets DATABRICKS_HOST and DATABRICKS_TOKEN` and `exit 1`; never echo either value and never use `set -x` (FR-009, FR-010)
  - Evidence: guard script run with bash: empty/empty, empty/set, set/empty → exit 1 with the exact message; set/set → exit 0.
- [X] T027 [US3] Add the validate step in the `bundle-validate` job in `.github/workflows/ci.yml`: same step-scoped secret `env` as T026, run `databricks bundle validate --target dev`; confirm `databricks.yml` defines a `dev` target and do not add `deploy` or `run` commands anywhere
- [X] T028 [US3] Fill the "Bundle validation secrets" section of `CONTRIBUTING.md` per research R10/R11 and `data-model.md` §4 `DATABRICKS_HOST`, `DATABRICKS_TOKEN`: which secrets to create and where (Settings → Secrets and variables → Actions); token for a dedicated non-admin identity with access to create its bundle directory; short lifetime and rotation; the Free Edition PAT precondition and the fallback to a full workspace; why fork and bot PRs fail and how a maintainer re-opens them from a branch in this repository
- [ ] T029 [US3] (Maintainer, manual; pending — remaining PR and negative cases only) Confirm a PAT can be created in the target workspace (research R11), create the two repository secrets, then run quickstart §6 steps 2–5 and §7 on a trusted PR; record the Free Edition outcome and the results (pass, broken-path fail, invalid-token fail, missing-secret fail, logs masked) for the PR description

**Checkpoint**: `bundle-validate` check is complete; it can never be satisfied by being skipped.

---

## Phase 6: User Story 4 - Failing checks block merging (Priority: P1)

**Goal**: Branch protection on `main` requires `lint`, `test` and `bundle-validate`, so a failing PR cannot merge.

**Independent Test**: A PR with `assert False` in a new test shows the merge button disabled with `test` required and failing; after removing it and getting one approval, the PR is mergeable (quickstart §8).

**Note**: P1, but placed after US2 and US3 because the gate requires all three check names to exist and report.

- [X] T030 [US4] Fill the "Branch protection on main" and "Checks run on every pull request" sections of `CONTRIBUTING.md` from contracts/ci-checks.md "Branch protection on `main`" (require PR with 1 approval; required checks `lint`, `test`, `bundle-validate`; require up-to-date branches; no bypass, include administrators), state that renaming a job is a breaking change for the rule (`data-model.md` §3 `Check.name`), and add the optional `gh api` command for applying the rule (research R13)
- [ ] T031 [US4] (Maintainer, manual; pending — needs repository admin rights) Apply the branch protection rule on `main` in the repository settings exactly as documented in T030
- [ ] T032 [US4] Run quickstart §8 on a throwaway PR with a deliberately failing test, confirm the merge is blocked and lists `test` as required and failing, then close the PR without merging; record the evidence for the PR description (SC-004) (pending — needs T031 and a real PR on GitHub)

**Checkpoint**: All four stories done; the checks are a gate, not advice.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T033 Fill the "Local setup" section of `CONTRIBUTING.md` with the exact commands in contracts/ci-checks.md "Local commands" (including the Windows activate line), and note that exit code 0 locally means the CI check passes on the same commit (FR-014)
- [X] T034 [P] Add a one-line pointer in `README.md` to `CONTRIBUTING.md` and the three CI checks
- [X] T035 [P] Security sweep: `git grep -n "dapi"` and a search for the workspace host return nothing in the repository; confirm `.github/workflows/ci.yml` has no `pull_request_target`, no `set -x`, secrets only in step `env`, and every third-party action pinned by full SHA with a `# vX.Y.Z` comment (SC-005, research R14)
  - Evidence: `git grep -n dapi` matches only the two spec lines that describe this check; the only host-shaped text is the placeholder `https://<workspace>.cloud.databricks.com` in CONTRIBUTING; `grep -c pull_request_target ci.yml` → 0, no `set -x`; `secrets.` appears only in step `env` of the guard and validate steps; `git ls-remote --tags` confirms checkout `3d3c42e…` = v7.0.1, setup-python `6d4fd22…` = v7.1.0, setup-cli `d6159e4…` = v1.32.0.
- [X] T036 Confirm FR-013: `git diff caf26d8 -- src/ databricks.yml` is empty (nothing beyond the already-committed whitespace fix), and the generator still writes byte-identical output to the pre-change run
  - Evidence: `git diff --stat caf26d8 -- src/ databricks.yml` empty (exit 0); `src/` is unchanged, so the generator is the same code, and `test_runs_are_byte_identical` passes.
- [ ] T037 Run quickstart §4 on a no-op PR into `main` and confirm all three checks appear without manual action and the whole workflow finishes in under 5 minutes (SC-001, SC-002); collect the evidence from T017, T018, T029, T032 and this task into the PR description, and list the intentional additions beyond F1 "Touches": `CONTRIBUTING.md`, the `README.md` pointer, and the whitespace-only SQL fix from `caf26d8` (pending — needs GitHub Actions runs)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: none
- **Foundational (Phase 2)**: after Setup; blocks all stories (shared `ci.yml` header and `CONTRIBUTING.md`)
- **US1, US2, US3 (Phases 3–5)**: after Foundational; independent of each other in function, but T016, T021 and T024–T027 all edit `.github/workflows/ci.yml`, so serialise those edits (or merge them carefully)
- **US4 (Phase 6)**: after US1, US2 and US3, because the rule requires all three check names
- **Polish (Phase 7)**: after all stories

### User Story Dependencies

- **US1 (P1)**: none beyond Foundational — the MVP
- **US2 (P2)**: none beyond Foundational
- **US3 (P2)**: none beyond Foundational; T029 needs a maintainer and workspace access
- **US4 (P1)**: needs US1, US2, US3; T031 needs repository admin rights

### Within Each Story

- US1: fixtures (T007–T010) → conftest (T011) → forecast tests (T012 → T013 → T014, same file) ; generator test (T015) is independent → CI job (T016) → validation (T017, T018)
- US2: config (T019, T020) → job (T021) → local validation (T022, T023)
- US3: job skeleton (T024) → trust gate (T025) → guard (T026) → validate (T027) → docs (T028) → maintainer run (T029)
- US4: docs (T030) → rule (T031) → failing PR (T032)

### Parallel Opportunities

- T002 and T003 in Setup
- T007, T008, T009, T010 and T015 (all different files) at the start of US1
- T019 and T020 are in the same file (`pyproject.toml`) but different tables; do them together in one edit if preferred
- US2 config work (T019, T020) and US3 docs (T028) can run alongside US1 test writing
- T034 and T035 in Polish

---

## Parallel Example: User Story 1

```bash
# Fixture CSVs and the generator test are independent files:
Task: "Create tests/fixtures/stores.csv (T007)"
Task: "Create tests/fixtures/products.csv (T008)"
Task: "Create tests/fixtures/promotions.csv header only (T009)"
Task: "Generate tests/fixtures/sales.csv with the deliberate gaps (T010)"
Task: "Update tests/test_generator.py with no-overlap and data/ checks (T015)"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1 Setup, Phase 2 Foundational
2. Phase 3 US1: fixture, conftest, forecast and generator tests, `test` job
3. **STOP and VALIDATE**: local pytest under 60 s, mutation checks fail as expected, a no-op PR shows `test` green

### Incremental Delivery

1. Setup + Foundational → workflow triggers only on PRs into `main`
2. US1 → `test` check (MVP)
3. US2 → `lint` check
4. US3 → `bundle-validate` check (needs maintainer secrets to go green)
5. US4 → branch protection turns the three checks into a merge gate
6. Polish → docs, security sweep, end-to-end timing

---

## Branch verification

[Run 51326163419](https://github.com/dbianco/retailForecast/actions/runs/51326163419) passed lint, test and bundle-validate on 05258be after the workflow corrections. Both preliminary round-two reviews passed for this commit. This push did not test the fork or bot rejection paths or merge enforcement. Keep push access restricted to trusted contributors because this branch runs credentialed validation.

[Run 51325364561](https://github.com/dbianco/retailForecast/actions/runs/51325364561) passed lint, test and bundle validation on ccb4eb5. The direct push trigger is intentional for this exercise.

T036 follow-up: extracted src/01_generate_data.py from 514e06c and ccb4eb5 with git show. Ran each in a separate temporary output folder using the same Python 3.11.18 environment. All 26 CSV paths and SHA-256 digests matched, including 23 monthly sales files. See the preliminary reviews in reviews/ for the original findings.

[GitHub Actions run 51323679743](https://github.com/dbianco/retailForecast/actions/runs/51323679743) tested commit ffcbcc2 on nsandrin-clean.

- T029 (partial). GitHub supplied both secrets. Attempt 1 received HTTP 403 on workspace/mkdirs with workspace:read. After updating the token, attempt 2 passed bundle validation on Free Edition. Lint and tests also passed. No deployment ran.
- The 403 is a scope failure. It does not cover invalid or missing credentials, broken paths, log masking or the fork gate. These checks remain open.
- T031, T032 and T037 remain outside this branch-only run. The repository reported no required checks on main at verification time. No protection settings were changed and no PR was opened.

## Notes

- Manual maintainer tasks (T029, T031) cannot be verified from a branch alone; their evidence goes in the PR description.
- Never write to `data/` from tests; never change behaviour in `src/` (FR-013).
- Commit after each phase; keep job names `lint`, `test`, `bundle-validate` stable.
