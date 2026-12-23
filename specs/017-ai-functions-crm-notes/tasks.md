---

description: "Task list for F16: AI on CRM notes (sentiment and weekly at-risk digest)"
---

# Tasks: AI on CRM Notes (F16)

**Input**: Design documents in `specs/017-ai-functions-crm-notes/`: spec.md, plan.md, research.md (R1 to R10),
data-model.md, contracts/, gates.md, quickstart.md, reviews/plan-review.md

**Tests**: Included (plan "Technical Context", spec User Story 5). In each phase, write the tests first and see them fail.

**Layout**: follows the F14 and F15 `tasks.md`. `.specify/` has no scripts or templates; do not reinitialise it.

## Format: `[ID] [P?] [Story] Description`

`[P]` = different files and no dependency on an unfinished task in the same phase. `FEATURE` means
`specs/017-ai-functions-crm-notes`.

Rules for every task:

- Code, comments, messages, prompts and test names in English. Python stays 3.9 compatible.
- CI tests need no network, workspace, Spark or `databricks-sdk`: `src/crm_ai_lib.py` takes the model call as an argument,
  and notebooks import platform packages only where they are used.
- No command, script or example uses the `DEFAULT` Databricks profile. Every `databricks` command that touches a workspace
  is written with `--profile <name>`, and with `-t open` on an open deployment.
- Both access modes of F7b work (FR-029). Enforced behaviour does not change, `05_access_control*.sql` and
  `05c_apply_access*.sql` are not edited, and no text claims regional access control for `open` mode.
- F16 works only in `workspace.retail_demo`: the SQL notebooks hard-code it, so the fill takes no `catalog` or `schema`.
- A workspace step that was not run is `NOT RUN` in `FEATURE/gates.md`, and its task is ticked `[X] NOT RUN` with a
  pointer to that line (FR-024). Ticking it never means it passed.
- Check `ai_query`, DDL and CLI syntax against current Databricks documentation before writing it; none has been tried here.
- SQL files are split on `;` and stripped of `--` comments by `tests/sql_harness.py`, so no string literal (the prompts
  in particular) may contain `;` or `--`.
- Do not commit unless the owner asks.

## Plan review warnings

| # | Warning | How it is settled | Tasks |
| --- | --- | --- | --- |
| W1 | An already ingested sample file is not read again | Artifacts amended (spec Assumptions, research R9, gate G8, quickstart B): full refresh of `bronze_odoo_crm_lead`; G8 checks that description values arrive, not only the column | T039, T041 |
| W2 | Caches are a new access class, "region filter, not granted" | Artifacts amended (research R10, data-model.md); contract text and grant, count and harness tests | T006, T007, T010 |
| W3 | A setup failure stopped `apply_access` and the serving tasks | Design changed (contracts/job.md, plan.md, research R4): the apply task then `crm_ai_setup` then `crm_ai`; F16 filters live in `09_crm_ai_setup.sql` and its grants in the `09c` notebooks; both `05c` are unchanged. FR-016 holds as written | T008, T010, T011, T012 |
| W4 | Garbled FR-008 | Sentence corrected in spec.md; digest tasks follow research R8 and contracts/views.md | T027, T029 |

## Tasks review warnings

| # | Warning | How it is settled | Tasks |
| --- | --- | --- | --- |
| TR1 | No task performs gate G8 | T034 does the full refresh and counts the values on an existing deployment, and requires a labelling run with `sentiment_calls` above 0 | T034 |
| TR2 | A command without `--profile` | Rule above; research R9 and quickstart B corrected | T034, T039, T041 |
| TR3 | The FR-025 order was asked of the view | The order belongs to the dataset 12 query (contracts/views.md) and is tested there | T021, T025 |
| TR4 | `catalog` and `schema` widgets disagree with the hard-coded settings block | Widgets and job parameters removed; README states the limit | T012, T024, T039 |
| TR5 | Misplaced sentence in data-model.md | Moved to a new "F16 access" section | none |

## Open access mode (F7b)

Added after F7b was merged (research R11, spec FR-029, gates G10 to G12): T006, T008, T011, T012, T017, T022, T024, T029,
T033, T034, T035, T038 to T041 and the new T042.

## Tasks re-review warnings

T043 to T045 were added later, so their numbers are out of sequence; they are listed where they run. T011 is now the bundle
tests and T012 the `databricks.yml` change (swapped, so tests come first); `reviews/tasks-review.md` uses the old numbers.

| Warning | How it is settled | Tasks |
| --- | --- | --- |
| Enforced-mode gates had no procedure | Procedure in quickstart B step 7 | T035 |
| The one-region hash check could not fail | It applies the `gold_customer_health` row filter and asserts rows were removed | T027 |
| The guard had no single home | `require_all_regions` in `src/crm_ai_lib.py`, called by `run_fill` | T013, T024, T033, T042 |
| No test of the task's failure rule | Failing and partial cases | T043, T044 |
| No local-runnable demo | `scripts/f16_local_demo.py` | T045 |
| Ordering labels | T011 and T012 swapped; T042 no longer `[P]` | T011, T012, T042 |

---

## Phase 1: User Story 1 - Know whether the platform can do it (P1)

**Goal**: one run says whether the pinned model call works on Free Edition, or records that it was not run.

**Independent test**: read `FEATURE/gates.md`: G1 to G3 each have a result or `NOT RUN`.

- [X] T001 [US1] **First task.** Create `scripts/f16_smoke_test.py`, a serverless notebook (`# Databricks notebook
  source`) for gates G1 to G3 of `FEATURE/gates.md`, per `FEATURE/research.md` R1, R5 and R6: two `ai_query` calls on
  scratch text with the pinned model, `temperature` 0.0, `max_tokens` 300 and `failOnError => false` (one classification;
  one summary of three rows in one request). Print the result struct's field names, any `errorMessage` or quota message,
  the number of calls, and `PASS` or `FAIL` per gate. Pass: both responses have a null `errorMessage` and the label is one
  of the three. It creates no table. Add the file to `per-file-ignores` in `pyproject.toml` (E402, E501).
- [X] T002 **NOT RUN: G1 to G3, see [gates.md](./gates.md) "Workspace tasks".** [US1] Ask the user for a workspace profile (never `DEFAULT`). If given, run the notebook and record each gate
  (command, output, verdict, date, calls made, quota message or "none") in `FEATURE/gates.md`; otherwise record G1 to G3 as
  `NOT RUN`. A `FAIL` on G1 keeps the local work going, and no file then claims real AI output (spec US1 scenario 2).

---

## Phase 2: Foundational (blocks US2 to US5)

**Purpose**: the harness, the library, the stand-in, the settings, the caches, their access and the job tasks.

- [X] T003 [P] Tests first: `tests/crm_ai/test_crm_ai_harness.py` for what `adapt` must translate in the F16 SQL:
  `sha2(x, 256)`, an ordered string aggregate, the conversion to `America/Argentina/Cordoba`, the ISO week's Monday, and
  `regexp_replace` replacing every match.
- [X] T004 In `tests/sql_harness.py` add those translations and `CRM_AI_SETUP_SQL`, so T003 passes and every existing test
  still does.
- [X] T005 [P] Create `tests/crm_ai/stubs.py` and `tests/fixtures/crm_ai/answers.json`: the stand-in for
  `call(items, settings)` of `FEATURE/contracts/ai-settings.md`. It answers from the fixtures, raises on an empty
  `model_pin`, counts items per kind, and can be told to return an error, nothing or a bad label for an item (FR-022).
- [X] T006 Tests first, in `tests/test_access_control_sql.py` (W2, W3): add the two cache tables to `NOTEBOOK_TABLES`;
  `test_job_order` expects the five tasks and dependencies of `FEATURE/contracts/job.md`, with every existing
  dependency unchanged; `grants()` reads `09c_crm_ai_grants.sql` as well as `05c`; the grant test skips contract rows whose
  restriction starts with "region filter, not granted"; `checked` goes from 14 to 16 with `09_crm_ai_setup.sql` added to
  `files`; a new test allows in `09` only `CREATE TABLE IF NOT EXISTS`, `CREATE OR REPLACE VIEW` and
  `ALTER TABLE ... SET ROW FILTER`, and in `09c_crm_ai_grants.sql` only `GRANT SELECT`.
- [X] T007 Edit `specs/008-region-row-filters/contracts/access-matrix.md` (W2): define the class **region filter, not
  granted** (a row filter and no `SELECT` for anyone; readers go through views) in the class list; add rows for
  `gold_opportunity_sentiment_cache` and `gold_weekly_at_risk_digest_cache` in that class and `crm_ai_run_log` as
  chain-wide. The "Applied in" column is `09_crm_ai_setup.sql` for the caches and
  `none` for the log, as for the F14 logs (the filter test reads that column); add a short prose section naming `crm_ai_settings`,
  `v_crm_sentiment_input` and `v_crm_digest_input` as internal, unfiltered and granted to no one. In
  `tests/sql_harness.py`, `access_rules` also reads the `ALTER TABLE ... SET ROW FILTER` statements of
  `09_crm_ai_setup.sql`.
- [X] T008 Create `src/09_crm_ai_setup.sql`: the three tables with the columns and types of `FEATURE/data-model.md`
  (`gold_opportunity_sentiment_cache`, `gold_weekly_at_risk_digest_cache`, `crm_ai_run_log`); the `crm_ai_settings` view
  between `-- settings begin` and `-- settings end`, exactly as `FEATURE/contracts/ai-settings.md` defines it (model
  `system.ai.meta-llama-3-3-70b-instruct`, `model_pin` computed, never typed); `SET ROW FILTER` with
  `retail_can_see_region` on `region` of both caches; no grant. Create also `src/09c_crm_ai_grants.sql`: `GRANT SELECT` on
  `crm_ai_run_log` to each of the seven groups (backticked, with the `noqa: disable=RF05` line `05c` uses), in a cell
  marked `SWAPPED`. Every statement is safe to repeat.
- [X] T009 [P] Tests first: `tests/crm_ai/test_crm_ai_settings.py`: the view has one row; `model_pin` changes when the
  model, `temperature`, `max_tokens` or either prompt changes and not otherwise; extracting the marked block returns that
  statement only and raises on a missing marker; the built request SQL names the settings' model, temperature,
  `max_tokens`, the prompt of the item's kind and `failOnError => false`, and never contains an item's text.
- [X] T010 Run `tests/test_access_control_sql.py` (all but `test_job_order`, which T012 satisfies) and `sqlfluff lint src`
  against T007 and T008, and fix until they pass (W2, W3).
- [X] T011 [P] Tests first: `tests/crm_ai/test_crm_ai_bundle.py`: the five tasks, their paths, outcomes and `run_if`; no
  task outside F16 depends on any of them; neither `05c` notebook names an F16 object (W3, FR-016); no F16 task names a
  group. In `tests/test_open_access_bundle.py` add `crm_ai_setup` to the joined set of
  `test_only_the_joins_run_after_an_excluded_branch` and the new dependencies to `test_task_dependencies`.
- [X] T012 In `databricks.yml` add the five tasks of `FEATURE/contracts/job.md`: `crm_ai_setup` (depends on both apply
  tasks, `run_if: AT_LEAST_ONE_SUCCESS`), `access_is_open_crm_ai`, `crm_ai_grants`, `crm_ai_grants_open` and `crm_ai`
  (depends on `crm_ai_setup`, notebook `./src/09b_crm_ai_fill.py`, no parameters); the schedule stays `PAUSED`; no new
  variable and no change to the targets; update the header comment and job description.
- [X] T013 Create `src/crm_ai_lib.py` (no pyspark, no network): settings block extraction, the request SQL builder (model
  and prompts escaped as literals; item text read from a temporary view as data, never spliced into SQL, since a
  description is untrusted), answer acceptance per `FEATURE/contracts/ai-settings.md` "Accepted answers", and chunking by
  20. It is also the only home of the fill guard: `require_all_regions(query)`, which runs
  `SELECT retail_can_see_region(CAST(NULL AS STRING))` and raises unless the result is true (FR-017), and of the outcome
  rule `check_outcome(calls, failed)`, which raises only when `calls > 0` and `failed == calls`
  (`FEATURE/contracts/job.md`). The library reaches the database through a `query(sql)` argument, so tests and the demo run
  it on DuckDB; put that DuckDB `query` (it applies `sql_harness.adapt`) in `tests/crm_ai/stubs.py`. T009 passes.

- [X] T042 Tests first, then the file: `tests/crm_ai/test_crm_ai_open_access.py` and `src/09c_crm_ai_grants_open.sql`
  (contracts/job.md "Grants"), after T008 and T013. The two grant notebooks grant the same objects; the open one grants only to
  `account users`, names no `retail-` group and warns in its header that there is no regional access control; their cells
  outside the header and `SWAPPED` are identical; neither grants a cache, an input view or `crm_ai_settings`, or anything
  but `SELECT`. With `05_access_control_open.sql` loaded and a user in no group, `require_all_regions` (T013) passes and
  each cache filter keeps every row; with the enforced functions it passes for `retail-hq` only.

**Checkpoint**: the access, job and settings tests pass with no story built.

---

## Phase 3: User Story 2 - See how each opportunity reads (P1) - MVP

**Goal**: descriptions flow from the CRM to silver, are labelled once per distinct text, and show in a dashboard table.

**Independent test**: `pytest tests/crm_ai tests/odoo tests/test_access_control_sql.py tests/test_dashboard_definition.py`
and quickstart section A.

### Description (FR-026, FR-027, research R9)

- [X] T014 [P] [US2] Tests first in `tests/odoo/test_optional_fields.py`: `description` is requested when `fields_get`
  lists it, and the extract still works when it does not.
- [X] T015 [US2] In `odoo/odoo_extract.py` add `description` to `OPTIONAL_FIELDS["crm.lead"]` and correct the "no HTML"
  comment, saying that this one free-text field is collected.
- [X] T016 [P] [US2] Tests first: `tests/crm_ai/test_crm_ai_description.py`, running the pipeline in DuckDB:
  `description_text` (`data-model.md` `silver_crm_opportunities.description_text`) strips tags and common entities, is
  NULL for empty, spaces-only and markup-only input, keeps Spanish text, and no gold table has a description column.
- [X] T017 [US2] In `src/pipeline/crm_pipeline.sql` add `description STRING` to the `schemaHints` of
  `bronze_odoo_crm_lead` (`data-model.md` `bronze_odoo_crm_lead.description`) and derive `description_text` in
  `silver_crm_opportunities`. The file is pinned by hash: update its constant in `BLOBS` of
  `tests/test_enforced_unchanged.py` in the same change, leaving the other three constants and `CLAUSES` as they are.
  In `tests/sql_harness.py` or `tests/fixtures/sql/` make fixtures without the key still load
  (research R10). T016 passes.
- [X] T018 [US2] Tests first: `tests/crm_ai/test_crm_ai_sample.py` over `data/odoo/crm_lead`: between 10% and 20% of
  records have no description; the texts are about 30 distinct English texts, about 10 per tone, with no email address,
  phone number or person's name; every record without its `description` key matches one hash committed in the test,
  computed from the file **before** T019 edits it.
- [X] T019 [US2] In `odoo/seed_odoo_crm.py` write sample descriptions from a new RNG stream (`SEED + 2`), so every other
  value stays identical; add the same `description` key to the committed `data/odoo/crm_lead` JSONL (same file name, no
  other change). T018 passes.

### Labels and view

- [X] T020 [P] [US2] Tests first: `tests/crm_ai/test_crm_ai_fill_sentiment.py` with the stand-in: no description, no
  call; one call per distinct text and one cache row per opportunity; second run makes 0 calls; one changed text makes 1
  call, or 0 if that text is already labelled (SC-006); error, empty answer or a fourth label stores nothing and is
  counted `failed`; one failed chunk does not stop the others; an interrupted run resumes without duplicates; a moved
  opportunity gets its new `region` with no call.
- [X] T021 [P] [US2] Tests first: `tests/crm_ai/test_crm_ai_views_sentiment.py`: `v_crm_sentiment_input` and
  `gold_opportunity_sentiment` per `FEATURE/contracts/views.md`: first 4,000 characters hashed and sent; `'no label'` when
  text or pin differ; region from the current opportunity, never the cache; a one-region reader sees only that region,
  also after a move; with the open functions a user in no group sees every row; no description column. Update
  `tests/test_access_control_sql.py` `checked` to 17.
- [X] T022 [US2] In `src/09_crm_ai_setup.sql` add `v_crm_sentiment_input` and `gold_opportunity_sentiment` (name, stage,
  status, region from `gold_crm_opportunities`, text from silver; `WHERE retail_can_see_region(region)`), and grant the
  display view to `account users` in both `09c` notebooks; add its row (region filter, applied in
  `09_crm_ai_setup.sql`) to the access contract.
  T021 passes.
- [X] T023 [US2] In `src/crm_ai_lib.py` add the sentiment fill of `FEATURE/contracts/job.md` steps 3 to 5 and 7: prune
  other pins, refresh `region`, select the missing items, call once per distinct text (copy an existing label of the same
  hash and pin), insert only absent keys, commit per chunk, return the counts. Fields:
  `data-model.md` `gold_opportunity_sentiment_cache.opportunity_id`, `gold_opportunity_sentiment_cache.content_hash`,
  `gold_opportunity_sentiment_cache.model_pin`, `gold_opportunity_sentiment_cache.sentiment`,
  `gold_opportunity_sentiment_cache.region`. T020 passes.
- [X] T024 [US2] In `src/crm_ai_lib.py` add `run_fill(query, call, setup_sql)`: `require_all_regions` first (T013, not
  repeated elsewhere), then publish the settings block read from `setup_sql`, the fills, the run log row and
  `check_outcome` (contracts/job.md steps 1 to 7). Create `src/09b_crm_ai_fill.py` (notebook, no widgets;
  `workspace.retail_demo` only), which only builds `query` and an `ai_query` implementation of `call` that collects each
  response once, and calls `run_fill` with the text of `09_crm_ai_setup.sql`. The run log row is appended and printed
  (`data-model.md` `crm_ai_run_log.sentiment_calls`, `crm_ai_run_log.reused`, `crm_ai_run_log.removed`,
  `crm_ai_run_log.failed`), also when items failed, and before `check_outcome` raises.

### Dashboard

- [X] T025 [US2] Add dataset 12 `crm_opportunity_sentiment` and its table widget on the `b2b` page to
  `src/dashboards/retail_sales_demand.lvdash.json` (keep the `indent=2` dump) and the same query to
  `src/03_dashboard_queries.sql`; set `EXPECTED_DATASETS = 12` in `tests/test_dashboard_definition.py`. Existing widgets
  are unchanged (FR-018). The query holds the order of `FEATURE/contracts/views.md` dataset 12,
  `ORDER BY opened_date DESC, opportunity_id` (FR-025); a test in `tests/crm_ai/test_crm_ai_views_sentiment.py` runs the
  dataset query in DuckDB on rows with a tied date and checks the order.

**Checkpoint**: the sentiment list works end to end offline.

---

## Phase 4: User Story 3 - Read the weekly at-risk digest (P1)

**Goal**: one digest per region and week, and a widget that says `digest`, `nothing_at_risk` or `not_available`.

**Independent test**: the digest tests and the dashboard tests.

- [X] T026 [P] [US3] Tests first: `tests/crm_ai/test_crm_ai_fill_digest.py` with the stand-in: one call per region with
  at-risk customers and none for the others; second run in the week makes 0; changed rows redo only that region; a new
  week produces a new digest; an empty answer stores nothing; `digest_calls` is logged.
- [X] T027 [P] [US3] Tests first: `tests/crm_ai/test_crm_ai_views_digest.py`: `v_crm_digest_input` ranking and ties
  (FR-009), at most five, fewer than five, a multi-region customer in each digest, a customer with no region in none, only
  the listed figures and no email; `gold_weekly_at_risk_digest` gives exactly one row per visible region with the three
  states and messages of `FEATURE/contracts/views.md`; an earlier week, another pin or another input hash is never shown;
  a one-region reader gets the same `input_hash` for that region as HQ and sees no other region. A DuckDB view reads its
  base tables unfiltered, so for that reader first replace `gold_customer_health` with
  `sql_harness.filtered_rows(con, "gold_customer_health")` (the any-region filter declared in the pipeline SQL), then query
  `v_crm_digest_input` and `gold_weekly_at_risk_digest`. The fixtures hold an at-risk customer of the reader's region and
  another region, and one of another region only; assert that the replacement removed rows, so the check can fail. Update
  `tests/test_access_control_sql.py` `checked` to 18.
- [X] T028 [US3] In `src/09_crm_ai_setup.sql` add `v_crm_digest_input` (from `gold_customer_health`, `health_level =
  'low'`, exploding `regions`; week is the Monday of the ISO week in `America/Argentina/Cordoba`).
- [X] T029 [US3] In the same file add `gold_weekly_at_risk_digest` (regions of `dim_store`,
  `WHERE retail_can_see_region(region)`, research R8), grant it to `account users` in both `09c` notebooks and add its
  access contract row.
  T027 passes.
- [X] T030 [US3] In `src/crm_ai_lib.py` add the digest fill to `run_fill` (job contract step 6):
  `data-model.md` `gold_weekly_at_risk_digest_cache.week_start`, `gold_weekly_at_risk_digest_cache.region`,
  `gold_weekly_at_risk_digest_cache.input_hash`, `gold_weekly_at_risk_digest_cache.model_pin`,
  `gold_weekly_at_risk_digest_cache.digest`, `gold_weekly_at_risk_digest_cache.customer_names`, and
  `crm_ai_run_log.digest_calls`. T026 passes.
- [X] T043 [US3] Test of the failing case, `tests/crm_ai/test_crm_ai_fill_outcome.py`: `run_fill` with a stand-in where
  every attempted call fails (error answers, and a query-level error of every chunk) raises, after storing nothing and
  appending the run log row. See it fail with the `check_outcome` call of T024 taken out, then restore the call.
- [X] T044 [US3] Test of the partial case, same file: with at least one call succeeding and one failing (also one chunk
  failing and another not), `run_fill` returns without raising, stores the successful items and logs `failed` above 0;
  a run with no call to make (all reused) also succeeds (FR-016).
- [X] T031 [US3] Add dataset 13 `crm_at_risk_digest` and its table widget titled "Weekly at-risk customers
  (company-wide figures)" to the dashboard file and `src/03_dashboard_queries.sql`; set `EXPECTED_DATASETS = 13`.

---

## Phase 5: User Story 4 - Change the AI settings safely (P2)

**Goal**: results of old settings are never shown and are removed by the next run.

**Independent test**: `pytest tests/crm_ai/test_crm_ai_pin.py`.

- [X] T032 [US4] Tests first and then fixes: `tests/crm_ai/test_crm_ai_pin.py`, over both caches: after a prompt change the
  views show nothing old **before** any fill (FR-012); the next fill removes every old-pin row before its first call,
  counts them `removed`, and recomputes all (SC-004); a run interrupted after the prune finishes without duplicates; the
  fill publishes a changed settings block on a standalone run before pruning (research R2). Fix
  `src/crm_ai_lib.py` or `src/09b_crm_ai_fill.py` as needed. Run the fill through `run_fill`.

---

## Phase 6: User Story 5 - Verify without a workspace (P2)

**Goal**: the whole flow is proven offline, with counted calls.

**Independent test**: `pytest tests/crm_ai` with no network and no account.

- [X] T033 [US5] Tests: `tests/crm_ai/test_crm_ai_offline.py`: pipeline, setup SQL and two fills on fixtures; the second
  run makes 0 stand-in calls (SC-003), all through `run_fill`; a request without a pin fails; with the enforced functions an identity outside
  `retail-hq` removes, publishes and produces nothing (FR-017); with the open functions a user in no group runs the whole
  fill; with no fill at all, every opportunity reads "no label" and each region "not available"
  or "nothing at risk". Fix what fails. The guard under test is `require_all_regions` of `src/crm_ai_lib.py` (T013).
- [X] T045 [US5] Offline demo (`docs/plan.md` "Track B pattern"): tests first, `tests/crm_ai/test_crm_ai_demo.py`; then
  `scripts/f16_local_demo.py`, run as `python scripts/f16_local_demo.py` after `pip install -r requirements-dev.txt`, with
  no network or account. It builds the pipeline and `09_crm_ai_setup.sql` in DuckDB on the fixtures (with at least one
  described opportunity and one at-risk customer), calls `run_fill` twice with the stand-in of `tests/crm_ai/stubs.py`,
  and prints for each run `sentiment_calls`, `digest_calls`, `reused`, `removed` and `failed`, then the rows of dashboard
  datasets 12 and 13 read from `03_dashboard_queries.sql`. Its first line says the answers are canned stand-ins, not real
  AI output. The test checks: calls above 0 on the first run, 0 on the second, rows for both datasets, and that line. Add
  the file to `per-file-ignores` in `pyproject.toml` if the path set-up needs it (E402).

---

## Phase 7: Workspace checks and polish

- [X] T034 **NOT RUN: G2 to G5, G8, G10, see [gates.md](./gates.md) "Workspace tasks".** Ask the user for a profile (never `DEFAULT`) and whether the workspace has the account groups; without them,
  use `-t open` and record the mode with every result. If given:
  `databricks bundle deploy --profile <name> [-t open]`, then `databricks bundle run retail_daily --profile <name>
  [-t open]`. On a deployment that had already run the pipeline (G8): after that run,
  `databricks bundle run retail_pipeline --full-refresh bronze_odoo_crm_lead --profile <name> [-t open]` (syntax checked
  first), run `retail_daily` again, and record the count of non-NULL `silver_crm_opportunities.description_text`, which
  must be above 0. Then check that the labelling run logged `sentiment_calls` above 0 (without that, G5 proves nothing),
  run `retail_daily` once more in the same week and record `sentiment_calls = 0` and `digest_calls = 0` (G5). Record G2 to
  G5, G8 and G10 (open mode) in `FEATURE/gates.md`; otherwise record them `NOT RUN`.
- [X] T035 **NOT RUN: G6, G7, G11, G12, see [gates.md](./gates.md) "Workspace tasks".** Record G7 (both widgets, identical over three refreshes) and, in open mode, G11 (guard passed with no group; a
  non-owner reads both views and the run log and is refused the caches). G6 and G12 need enforced mode: record them
  `NOT RUN` without account groups. On a workspace that has the groups, deploy and run without `-t open` (T034), with the
  job identity in `retail-hq`, and follow `FEATURE/quickstart.md` B step 7 for G6 and G12; G10 and G11 are then `NOT RUN`.
  Anything not run is `NOT RUN`.
- [X] T036 **NOT RUN: G9, see [gates.md](./gates.md) "Workspace tasks".** [P] Record G9 (a live Odoo returns `description` and `odoo/odoo_extract.py --full` carries it) or `NOT RUN`.
- [X] T037 [P] Add to `genie/genie_space_setup.md` that the F16 views are not added to the space (research R10).
- [X] T038 [P] Update `CLAUDE.md`: an F16 architecture bullet (job order, filters in `09_crm_ai_setup.sql`, grants in the `09c` notebooks and not `05c`,
  the pin, what is unverified), the access bullet's "grants in `05c`" rule, the new `09c` grant pair, what `open` mode shows (every opportunity label
  and digest, to every user), and thirteen dashboard datasets. The access bullet stays on one line with its warning
  phrases (`tests/test_open_access_bundle.py` reads it).
- [X] T039 Update `README.md` (FR-023, W1): run order, running the fill alone, changing the settings, cost in calls (about
  30 sentiment calls and at most 6 digest calls on the sample), the offline demo command (T045), real descriptions are sent to the hosted model, the
  full-refresh step of research R9 for a workspace that already ran the pipeline, `odoo_extract.py --full` for a live CRM,
  the data model and access lists, the dashboard section, and what is unverified. Also: F16 works only in
  `workspace.retail_demo`; every command has `--profile <name>`; under "Open access mode", that every workspace user sees
  every opportunity label and every region's digest (no regional access control), that the two `09c` notebooks differ
  only in the run log grant, and, in "Switching modes", the line
  ``REVOKE SELECT ON TABLE workspace.retail_demo.crm_ai_run_log FROM `account users`;``; add the new notebooks to the file
  table.
- [X] T040 Run `ruff check .`, `sqlfluff lint src` and `pytest --cov --cov-fail-under=80`; confirm with `git diff` that
  the two `05_access_control*.sql`, the two `05c` notebooks, the retail pipeline and the rest of `data/` are unchanged and no secret is in any file; record
  in `FEATURE/gates.md`.
- [X] T041 Check `FEATURE/gates.md` against FR-024: G1 to G12 each have evidence or `NOT RUN`; add `databricks bundle
  validate --profile <name>` (and the same with `-t open`) as its own line if it was not run; G8 is judged on description values (W1), recorded `NOT RUN` without an
  existing deployment.

---

## Dependencies & Execution Order

- T001 then T002 come first (FR-001). `NOT RUN` does not stop local work.
- Phase 2: T003 → T004; T005 and T009 beside them; T006 → T007 → T008 → T010; T011 → T012; T009 → T013 → T042 (also needs
  T008).
- US2: needs Phase 2. T014 → T015; T016 → T017; T018 → T019; T020 and T021 → T022 → T023 → T024 → T025.
- US3: needs Phase 2 and T024 (the notebook). It does not need the description, but shares
  `09_crm_ai_setup.sql`, `crm_ai_lib.py`, the access tests and the dashboard files with US2, so run it after US2.
- US3 ends T030 → T043 → T044 → T031.
- US4 and US5: after US2 and US3; T033 → T045 (T045 also needs T025 and T031).
- Phase 7: T034 → T035 after all stories; T036 to T038 in parallel; then T039, T040, T041.

## Parallel Examples

- Phase 2: T003, T005, T009, T011.
- US2: T014, T016 (different test files), later T020, T021.
- US3: T026, T027.
- US4, US5: single tasks, can run beside each other.
- Polish: T036, T037, T038.

## Implementation Strategy

MVP is Phases 1 to 3: the smoke test (or its `NOT RUN` record) and the sentiment list, tested offline. Stop and validate
with quickstart section A. Then the digest (US3), the pin and offline proofs (US4, US5), and polish. Workspace tasks
(T002, T034 to T036) stay `NOT RUN` until the user names a profile. Commit only when the owner asks.
