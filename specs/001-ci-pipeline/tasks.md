# Tasks: CI Pipeline: Tests, Linting and Bundle Validation

**Input**: Design documents from `/specs/001-ci-pipeline/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/ci-workflow.md, contracts/generator-module.md, quickstart.md

**Tests**: Requested by the spec (FR-003 to FR-006), so test tasks are included. The constitution is an unfilled template, so no extra gates apply.

**Organization**: Tasks are grouped by user story. Phases follow priority: P1 stories (US1, US2, US6), then P2 (US3, US4), then P3 (US5). Branch is `feature/F1-ci-pipeline`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story the task belongs to
- Source code, comments and test names are in English.

## Path Conventions

Single project: `src/` (flat), `tests/`, `.github/workflows/`, repo-root config files (see plan.md Project Structure).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Tooling configuration shared by lint, tests and CI.

- [X] T001 Create `requirements-dev.txt` at the repo root with pinned versions of numpy, pandas, scikit-learn, pytest, ruff and sqlfluff (split by comment into "test" and "lint" groups so the CI jobs can install only what they need)
- [X] T002 Create `pyproject.toml` at the repo root with `[tool.pytest.ini_options]` (`testpaths = ["tests"]`, `pythonpath = ["src"]`), `[tool.ruff]` (line length about 130, rule sets `E,F,W,I,B`, `builtins` for `dbutils`, `spark`, `display`; per-file ignore `E402` for notebook-style files) and `[tool.sqlfluff]` (`dialect = databricks`), per research.md R6 and R7
- [X] T003 [P] Create `tests/conftest.py` (no `tests/__init__.py`) with fixture loaders `stores`, `products`, `sales`, `promotions` reading `tests/fixtures/*.csv` (depends on T002 for `pythonpath`)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The importable generator module and the fixture dataset, needed by US3, US4 and US5.

**⚠️ CRITICAL**: No test story can start until this phase is complete.

- [X] T004 Create `src/generate_data_lib.py` by moving all generator logic out of `src/01_generate_data.py`: constants `SEED`, `START`, `END`, `PROMO_END`, `MONTHS_TO_WRITE` unchanged; `build_dimensions(rng)`, `build_promotions(rng, products, stores)`, `build_sales(rng, stores, products, promos)` with unchanged behavior; new `generate(out_dir=None, seed=SEED)` returning the dict with keys `stores`, `products`, `promotions`, `sales` and writing the same CSV layout when `out_dir` is given. No import-time side effects and no `dbutils`. Follow contracts/generator-module.md
- [X] T005 Reduce `src/01_generate_data.py` to a thin notebook wrapper: keep the `# Databricks notebook source` header, markdown cells and the `output_dir()` logic (widget, CLI argument or `./data`), import `generate_data_lib`, call `generate(output_dir())` and print the same summary line (depends on T004)
- [X] T006 Verify the refactor is output-neutral (FR-016, quickstart step 2): generate with the original code from `git show HEAD:src/01_generate_data.py` into a scratch dir under the scratchpad, generate with the new wrapper into another, and confirm `diff -r` is empty and both equal the `sales`, `stores`, `products` and `promotions` folders in `data/`. Do not modify `data/`. Record the result in the PR description (depends on T005)
- [X] T007 Build the fixture dataset in `tests/fixtures/` per data-model.md "Fixture dataset": `stores.csv` (exactly 2 rows), `products.csv` (exactly 3 rows), `sales.csv` (columns `sale_date, store_id, product_id, units_sold, unit_price, discount_pct, net_revenue`; 120 consecutive days x 2 x 3 = 720 rows; no deliberate bad rows) and `promotions.csv` (only the 3 product ids; at least one region-limited and one chain-wide promotion; one starting after the last sale date). Derive them from `generate_data_lib` with a small script and document it in `tests/fixtures/README.md` (depends on T004)

**Checkpoint**: Generator importable, output proven identical, fixtures committed.

---

## Phase 3: User Story 1 - Automatic checks on every pull request (Priority: P1) 🎯 MVP

**Goal**: Lint, tests and bundle validation run by themselves on every PR and each reports its own status.

**Independent Test**: Open a PR with a trivial change; `lint`, `test` and `bundle-validate` all start and report. Then push a failing test, a lint error and a broken `databricks.yml` in turn; the matching job fails each time (quickstart step 4).

- [X] T008 [US1] Create `.github/workflows/ci.yml` with triggers `pull_request` (branches `[main]`, types opened, synchronize, reopened) and `push` to `main`, workflow-level `permissions: contents: read`, and the three independent jobs named exactly `lint`, `test` and `bundle-validate`, per contracts/ci-workflow.md (FR-001, FR-002, FR-012)
- [X] T009 [US1] In `.github/workflows/ci.yml` job `lint`: checkout, `actions/setup-python` 3.11 with `cache: pip`, install only ruff and sqlfluff from `requirements-dev.txt`, run `ruff check .` then `sqlfluff lint src`
- [X] T010 [US1] In `.github/workflows/ci.yml` job `test`: checkout, setup-python 3.11 with pip cache, install numpy, pandas, scikit-learn and pytest from `requirements-dev.txt`, run `pytest`
- [X] T011 [US1] In `.github/workflows/ci.yml` job `bundle-validate`: checkout, install the CLI with `databricks/setup-cli` pinned to a released tag, run `databricks current-user me` as its own step (auth check, so an expired token is distinguishable from a definition error), then `databricks bundle validate` against the default target. Validate only; nothing is deployed or run
- [X] T012 [US1] Make `ruff check .` pass on the current code base (SC-007, FR-009): run it, fix real violations, and add only narrow documented per-file ignores in `pyproject.toml` for notebook-style files (`# COMMAND ----------`, `dbutils`) and the Odoo scripts (depends on T002)
- [X] T013 [US1] Make `sqlfluff lint src` pass on the current SQL (SC-007, FR-009): run it on `src/**/*.sql`, handle Databricks-only constructs (`CREATE OR REFRESH STREAMING TABLE`, `MEASURE(...)`, `-- MAGIC` headers, `${}`) with narrow `exclude_rules` documented in `pyproject.toml`; treat `src/03_dashboard_queries.sql` as plain SQL; parse failures must fail loudly, and any unparseable file goes in a commented `.sqlfluffignore` rather than dropping rules globally (depends on T002)

**Checkpoint**: All three checks exist and the lint jobs are green on the current code. Test job is green after US3 and US4 add tests (an empty `pytest` run exits non-zero, so keep T010 and T016 to T023 in the same PR).

---

## Phase 4: User Story 6 - Credentials never live in the repository (Priority: P1)

**Goal**: Bundle validation authenticates from encrypted secrets only; nothing is committed or logged.

**Independent Test**: `git grep -i "dapi"` has no hits; the check log does not show the token; forked PRs still run lint and tests.

- [X] T014 [US6] In `.github/workflows/ci.yml` pass `DATABRICKS_HOST` and `DATABRICKS_TOKEN` from `secrets.*` as `env` on the `current-user me` and `bundle validate` steps only (data-model.md "Workspace credential"); never echo them, write a config file or pass them as command-line arguments (FR-014)
- [X] T015 [US6] In `.github/workflows/ci.yml` add the fork guard to `bundle-validate`: run the validation steps only when `github.event.pull_request.head.repo.full_name == github.repository` (or on `push`), and otherwise run a single step that prints "skipped: no secrets available on fork PRs", so lint and tests still run on forks (research.md R8)

**Checkpoint**: Credential handling complete. Docs for creating and rotating the token are in T028.

---

## Phase 5: User Story 2 - Failing checks block the merge (Priority: P1)

**Goal**: A PR with any failing required check cannot be merged into `main`.

**Independent Test**: With protection on, open a PR with a failing test and confirm the merge button is disabled.

Branch protection is a repository setting and cannot be committed, so this phase is documentation plus a maintainer step.

- [X] T016 [US2] Write the "Branch protection" section in `CONTRIBUTING.md` (create the file if it does not exist): Settings, Branches, rule for `main`, require status checks `lint`, `test`, `bundle-validate` (names must match the job names in `.github/workflows/ci.yml`), require branches to be up to date, plus the optional `gh api` command. State that it is enabled only after the first green run on `main` (SC-007, research.md R10)
- [ ] T017 [US2] After merge, maintainer enables the rule and demonstrates once each failure type blocks a PR: failing test, lint violation, invalid bundle (SC-002). Record the evidence (PR links) in the PR description. This is a manual step outside the repo

**Checkpoint**: Reports become a guarantee.

---

## Phase 6: User Story 3 - Tests protect the forecast library (Priority: P2)

**Goal**: Look-ahead leaks, wrong metrics and a broken panel fill are caught by the suite.

**Independent Test**: `pytest tests/test_forecast_*.py` passes; changing a lag to 27 makes a test fail.

- [X] T018 [P] [US3] Create `tests/test_forecast_features.py`: for `add_features` in `src/forecast_lib.py` run on the fixture data, assert every sales-derived feature (`lag_*` and `mean_*_lag28` columns) has a lag of at least `HORIZON` (28) by name, and also verify values by shifting a known series (a value at day t appears at day t+N) so a wrong shift is caught (FR-003, research.md R4)
- [X] T019 [P] [US3] Create `tests/test_forecast_metrics.py`: `wape` and `bias` on small hand-calculated arrays, including at least one case with a non-zero bias, plus the zero-actuals edge case if the function defines behavior for it (FR-004)
- [X] T020 [P] [US3] Create `tests/test_forecast_panel.py`: using `build_panel` with sales that have gaps, assert missing days up to the last sale date are 0.0 and the days after it (the forecast days) are NaN (FR-005)

**Checkpoint**: US3 passes independently.

---

## Phase 7: User Story 4 - Tests protect the data generator (Priority: P2)

**Goal**: Row counts, the 335 deliberate bad rows and seed determinism are guarded.

**Independent Test**: `pytest tests/test_generator.py` passes; changing the seed handling makes the determinism test fail.

- [X] T021 [US4] Create `tests/test_generator.py` with a module-scoped fixture that calls `generate()` once in memory (no `out_dir`) for the default size, then assert: sales rows 335,520; null `store_id` count 167; `units_sold < 0` count 168; total bad rows 335 (FR-006, research.md R2). Depends on T004
- [X] T022 [US4] In `tests/test_generator.py` add the determinism test: call `generate(out_dir, seed=42)` twice into two `tmp_path` directories and compare per-file hashes, and assert a different seed produces different output (research.md R3). Depends on T021 (same file)
- [X] T023 [US4] In `tests/test_generator.py` add an import-safety test: importing `generate_data_lib` writes no files and needs no `dbutils` (contracts/generator-module.md), and `generate(None)` returns the keys `stores`, `products`, `promotions`, `sales`. Depends on T022 (same file)

**Checkpoint**: US4 passes independently.

---

## Phase 8: User Story 5 - Fast feedback from a small fixture dataset (Priority: P3)

**Goal**: The suite is quick and the fixture has the promised shape.

**Independent Test**: A clean checkout runs `pytest` in under 60 seconds and the fixture assertions pass.

- [X] T024 [US5] Create `tests/test_fixtures.py` asserting the fixture shape from data-model.md: `tests/fixtures/stores.csv` has exactly 2 rows, `tests/fixtures/products.csv` exactly 3, `tests/fixtures/sales.csv` exactly 120 distinct `sale_date` values and 720 rows, no null `store_id` and no negative `units_sold`, and `tests/fixtures/promotions.csv` references only the 3 product ids (spec FR-010)
- [X] T025 [US5] Measure the full suite with `pytest --durations=10` on a clean checkout (fresh venv), confirm it finishes under 60 seconds (FR-011, SC-004) and, if the in-memory 335,520-row generation dominates, keep it module-scoped and shared. Record the time in the PR description

**Checkpoint**: All stories done.

---

## Phase 9: Polish & Cross-Cutting Concerns

- [X] T026 [P] Add a "Local checks" section to `CONTRIBUTING.md` (and a short pointer in `README.md`): `pip install -r requirements-dev.txt`, `ruff check .`, `sqlfluff lint src`, `pytest`, `databricks bundle validate` (FR-017)
- [X] T027 [P] Add a "Mutation proof" section to `CONTRIBUTING.md` (or `specs/001-ci-pipeline/quickstart.md` reference) listing the manual guard checks from quickstart step 3, then actually run them once: lag 27, `wape` without `abs`, no zero-fill in `build_panel`, changed bad-row rate or seed. Each must fail at least one test, then revert (SC-005)
- [X] T028 [P] Add a "Workspace token" section to `CONTRIBUTING.md`: create a dedicated personal access token with a short expiry, store it as repository secrets `DATABRICKS_HOST` and `DATABRICKS_TOKEN`, and rotate it (FR-015). Confirm PAT availability on Free Edition and note that tokens cannot be scoped finely there (research.md R8) _(not confirmable from docs; CONTRIBUTING.md tells the maintainer to check Settings, Developer, Access tokens)_
- [X] T029 Update `CLAUDE.md` Commands section and the line saying there is no test suite or linter: add the lint and test commands and mention `src/generate_data_lib.py`
- [X] T030 (done 2026-12-24. Steps 1 to 3 pass locally: ruff, sqlfluff, 1105 tests, `bundle validate`, generator output identical to `data/`, each of the five guards makes a test fail. `git grep -i dapi` finds only the spec text and `data/` is unchanged. Step 4: run 51386735538 passes `lint`, `test`, `bundle-validate`, `adapter` and `odoo`; the jobs take 21 s to 153 s and `bundle-validate` 11 s, so about 3 minutes of compute. The run took 368 s in total because `bundle-validate` waited about 5 minutes for the owner's approval of the environment `databricks-validate`, so SC-003 holds for compute time and not for wall time while that approval is required. Until 2026-12-23 `bundle-validate` failed on every run (HTTP 403, token without the `sql` scope); the credentials were fixed outside the repository) Run the complete quickstart.md validation (steps 1 to 4) and confirm `git grep -i "dapi"` has no hits, `git status` shows `data/` unchanged, and the whole workflow finishes in under 5 minutes (FR-012, SC-003, SC-006)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: starts immediately
- **Foundational (Phase 2)**: depends on Setup; blocks all stories
- **US1 (Phase 3)**: depends on Foundational for config (T002); T012 and T013 only need Setup
- **US6 (Phase 4)**: edits the same `ci.yml` as US1, so it follows T008 to T011
- **US2 (Phase 5)**: docs can start any time; T017 needs all CI jobs merged and green on `main`
- **US3, US4 (Phases 6, 7)**: depend on Foundational (T004 to T007); independent of each other
- **US5 (Phase 8)**: depends on T007 and, for timing, on US3 and US4
- **Polish**: after all stories

### Within Stories

- T004 → T005 → T006; T004 → T007
- T008 → T009, T010, T011 (same file, apply sequentially) → T014 → T015
- T021 → T022 → T023 (same file)

### Parallel Opportunities

- T003 with T001/T002 once T002's `pythonpath` is known
- T012 and T013 (different tools, `pyproject.toml` edits need care: coordinate the file)
- T018, T019, T020 (different files)
- US3 and US4 in parallel after Phase 2
- T026, T027, T028 (different sections; keep one editor on `CONTRIBUTING.md` or merge carefully)

## Parallel Example: User Story 3

```text
Task: "Create tests/test_forecast_features.py"
Task: "Create tests/test_forecast_metrics.py"
Task: "Create tests/test_forecast_panel.py"
```

## Implementation Strategy

### MVP First

1. Phase 1 and 2 (config, generator refactor, fixtures)
2. Phase 3 (workflow plus a green lint on `main`) and Phase 4 (secrets handling)
3. Land US3 and US4 tests in the same PR so the `test` job is green (a `pytest` run with zero tests exits non-zero)
4. Validate, then the maintainer enables branch protection (US2)

### Incremental Delivery

1. Setup + Foundational → generator importable, fixtures ready
2. US1 + US6 → workflow with credential handling
3. US3, US4 → guards on the forecast library and generator
4. US5 → timing and fixture shape
5. US2 → branch protection after the first green run on `main`

## Notes

- Do not edit `data/`; it contains deliberate bad rows.
- No runtime behavior changes beyond the generator restructure (FR-016).
- Commit after each task or logical group.
