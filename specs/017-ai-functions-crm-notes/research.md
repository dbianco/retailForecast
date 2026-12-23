# Research: AI on CRM notes (F16)

Documentation read on 2026-12-23: `docs.databricks.com/aws/en/` pages `sql/language-manual/functions/ai_query`
(dated 2026-12-15), `large-language-models/ai-query` (2026-12-16), `getting-started/free-edition-limitations`
(2026-11-16), `machine-learning/foundation-model-apis/supported-models` and `.../limits`. Nothing ran in a workspace.

## R1. What this plan replaces in docs/plan.md (F16)

`docs/plan.md` is not edited in this stage. Where it differs, this plan wins:

| docs/plan.md wording | Replaced by |
| --- | --- |
| `ai_classify` and `ai_summarize` store the results | `ai_query` with a fixed model, temperature 0 and our own prompts |
| Smoke test: `ai_classify` on one row, `ai_summarize` on three rows | Two `ai_query` calls with the pinned model: one classification, one summary of three rows in one request. Pass: both return a response with a null `errorMessage`, and the label is one of the three. Record the calls made and any quota message; SQL exposes no response headers, so "no headers" is a valid record |
| Test stubs for `ai_classify` and `ai_summarize` | One stand-in for the model call that answers from fixtures, rejects a request with no `model_pin` and counts calls (R10) |
| Zero `ai_classify` or `ai_summarize` calls on the second run | Zero `ai_query` calls |
| Cache tables and views in `src/pipeline/crm_pipeline.sql`; views over `silver_crm_opportunities` | A setup notebook and a fill job task (R2); region from `gold_crm_opportunities` (R3) |
| Key `iso_week`; pin history in `crm_pipeline.sql` | Key `week_start` (the Monday of the ISO week); pin history in the Git history of `src/09_crm_ai_setup.sql` |

This settles review warning 5 (smoke test wording).

## R2. Where the cache is filled and where the pin lives (verified mismatch)

`crm_pipeline.sql` holds only `CREATE OR REFRESH` streaming tables and materialized views. A declarative pipeline has no
place for `DELETE` then `INSERT`, so the F16 entry cannot be built as written.

- **Decision**: plain Delta cache tables; `src/09_crm_ai_setup.sql` (tables, settings view, input and display views);
  `src/09b_crm_ai_fill.py` (job task); logic in `src/crm_ai_lib.py`.
- **Pin**: the view `crm_ai_settings` holds model, temperature, `max_tokens` and both prompts as literals and computes
  `model_pin` as `sha2` over exactly those columns. The fill reads that row and writes its values into the `ai_query`
  statement, so the identifier is derived from what is used. The display views join on the same view.
- The fill first re-runs the marked `crm_ai_settings` statement of the setup file, so a standalone run publishes a
  changed setting before it prunes. A failed or skipped prune then cannot show old results (FR-012). A setting edited
  in Git takes effect when the setup task or the fill runs, not at `bundle deploy`.
- **Alternatives rejected**: constants in Python (a view cannot know the pin if the fill is skipped); a settings table
  written by the fill (same problem); `foreachBatch` or a pipeline sink (more machinery for the same DML).

## R3. Region source (verified mismatch)

`silver_crm_opportunities` has no region, row filter or grant. `gold_crm_opportunities` has `region` and
`retail_can_see_region`, and holds opportunities only (`type = 'opportunity'`), as the spec assumes.

- **Decision**: views take name, stage, status and region from the gold table and the description from silver. The
  description is **not** added to the gold table, which `account users` and Genie can read (FR-020). A view reader needs
  no grant on silver; the gold row filter still applies to the reader (workspace gate G6).

## R4. Access to the caches and the stale region (review warning 4)

- **Decision** (the same in both access modes, R11), four layers: (1) the display view takes the region from the **current** opportunity, never from the
  cache; (2) no `SELECT` is granted on either cache table: readers go through the views; (3) each cache has a `region`
  column and a row filter set in `09_crm_ai_setup.sql` (the CLAUDE.md rule; not `05c`, see contracts/job.md); (4) every fill updates the stored region to the current one,
  with no AI call.
- A moved opportunity therefore shows at once to the new region only. Until the next fill its label may read
  "no label" there, because the cache row still carries the old region.
- **Alternative rejected**: region in the cache key (pays for a new call when only the store changed).

## R5. Model, version and parameters (review warning 1)

- **Decision**: `system.ai.meta-llama-3-3-70b-instruct`, `temperature` 0.0, `max_tokens` 300, `failOnError => false`.
  It is the model of the documentation examples, on the batch-optimised list, text only and open weight.
- **Version**: the model name carries it (`3-3`). `ai_query` returns no served version, so there is no separate version
  value. A change behind the same name is not detectable (spec risk).
- The `databricks-*` endpoint names are the legacy path; newer documentation uses the `system.ai.*` model services.
- **Risks**: the documentation announces the retirement of Llama 3.3 70B in Europe and Asia Pacific on 2027-01-31
  (batch inference too in Asia Pacific), and the region of a Free Edition workspace is not known here (gate G1). If the
  model is refused, the engineer picks another chat model in `09_crm_ai_setup.sql`; the pin changes by itself. A
  reasoning model may return another response shape, so rerun the smoke test.

## R6. ai_query behaviour relied on

| Behaviour | Documented | Still a gate |
| --- | --- | --- |
| Not on SQL Warehouse Classic; needs Runtime 15.4 LTS or above (17.3 announced) | yes | G1: serverless notebook of a Free Edition job |
| `failOnError => false` returns the response and `errorMessage`; an endpoint error nulls the response; **other errors fail the whole query** | yes | G2: exact struct field names |
| `modelParameters` must be constants; `temperature` defaults to 0.0 (still passed explicitly) | yes | G2 |
| `system.ai.*` requests go through Unity Gateway; permission on the model service is checked | yes | G3: the job identity may query it |
| Temperature 0 gives identical output | **no**: not promised | none; repeatability comes from the cache |

Limits: the limits page lists 1,000,000 input tokens per minute, 100,000 output and 360,000 requests per hour for this
model, not specific to Free Edition. The Free Edition page lists **no AI Functions quota**; it says "certain models not
available" and that exceeding the fair-use quota stops compute for the day. Both are unknown until G1.

## R7. Call budget, batching and failures

- About 700 opportunities. The fill calls **once per distinct text** and writes one cache row per opportunity, so the
  sample data (about 30 texts, R9) costs about 30 calls plus at most 6 digest calls. SC-006 means one call when the new
  text is not already labelled.
- Items go in chunks of 20, one query and one commit per chunk, so a quota stop keeps what was stored. The response is
  collected once and then inserted, so no expression evaluates `ai_query` twice.
- A null response, an `errorMessage` or a label outside the three counts as failed and stores nothing. A query-level
  error fails its chunk only; the others are still tried. The task fails only when every attempted call failed.
- `crm_ai` is a leaf task: nothing depends on it (FR-016).

## R8. Digest display (review warnings 2 and 3)

- **Decision**: the digest view has one row per visible region with `state`: `digest` (a stored row of the current week,
  current pin and current input hash), `nothing_at_risk` (no at-risk customer now; computed live, no call) or
  `not_available` (at-risk customers but no matching row: not produced, failed or outdated, which the widget does not
  tell apart; the run log does). "Nothing at risk" also shows before the first fill.
- **Week**: only the current ISO week in `America/Argentina/Cordoba` (the job's time zone), per region. An earlier week is
  never shown, even if it still matches. With the schedule paused, the widget reads "not available" after Monday until a run.
- **Input**: the view `v_crm_digest_input` builds the ranked text of at most five customers per region (FR-009) from
  `gold_customer_health`, exploding `regions`; totals are company-wide. The fill and the display view read this one
  view, so their hashes cannot differ.

## R9. Description and sample data

- Odoo's `crm.lead.description` is an HTML field. The extract takes it as an optional field (as `x_contract_start`);
  bronze declares `description STRING` in `schemaHints`; silver derives `description_text` (tags and `&nbsp;` and other
  common entities removed, blank becomes NULL). Requests use its first 4,000 characters, and the hash covers what is sent.
- Samples: about 10 English texts per tone and about 15% of records without one. The seed uses a new RNG stream
  (`SEED + 2`), so other values stay identical. The committed `data/odoo/crm_lead` file gets the key added and no other
  change; a test compares every record without `description` to a committed hash.
- A CRM already extracted needs `odoo_extract.py --full` to pick the field up.
- **A workspace that already ingested the sample** gets nothing from the edited file: it keeps its name, and
  `bronze_odoo_crm_lead` (streaming over `read_files`) does not read it again. After a run of `retail_daily` has copied it
  to the volume, do a full refresh of that table (`databricks bundle run retail_pipeline --full-refresh
  table:bronze_odoo_crm_lead --profile <name>`, plus `-t open` on an open deployment; syntax from the CLI 1.32 help, not run) and run `retail_daily` again. The refresh
  reloads only the files still in the volume. A fresh workspace needs none of this.

## R10. Testing, dashboard and Genie

- `crm_ai_lib` takes the model call as a parameter. Tests pass a stand-in from fixtures that fails without a
  `model_pin` and counts calls; a second test checks the generated `ai_query` SQL (model, temperature, `failOnError`).
  The SQL views run in DuckDB; `sql_harness.adapt` gains `sha2`, the ordered string aggregate, the time zone
  conversion and global `regexp_replace`, and adds a null `description` where a test fixture has none.
- `tests/test_enforced_unchanged.py` pins `src/pipeline/crm_pipeline.sql` by blob hash. F16 changes that file on purpose,
  so the same change updates the constant; its filter and mask clauses, the other three pinned files and their constants
  stay as they are.
- `tests/test_dashboard_definition.py` requires 13 datasets (now 11), identical queries in `03_dashboard_queries.sql`,
  the `indent=2` dump and unqualified names. Both widgets are tables on the `b2b` page.
- Contract tests to extend: `specs/008-region-row-filters/contracts/access-matrix.md` gains the class **region filter,
  not granted** for the two caches. In `tests/test_access_control_sql.py`: `NOTEBOOK_TABLES`, `test_job_order`, the grant
  test (skips that class and reads `09c_crm_ai_grants.sql` as well as `05c`), the `checked == 14` count (18 with the two
  caches and the two views), and `sql_harness.access_rules` (reads the filters of `09_crm_ai_setup.sql`).
- **Genie**: the new views are not added to the space; `genie/genie_space_setup.md` says so.

## R11. Open access mode (F7b)

F7b was merged after the first version of these documents. The only workspace available is Free Edition with no account
groups, so F16 can run there only with `access_mode=open`. Nothing of F7b or F16 has run in a workspace.

- **Shared by both modes**: `09_crm_ai_setup.sql` (tables, views, row filters, settings) holds **no grant**. The filters
  and the `WHERE retail_can_see_region(region)` of the views stay; in `open` mode the function returns true (F7b FR-004,
  FR-006).
- **Grants** follow the F7b pattern: a condition task and two notebooks, `09c_crm_ai_grants.sql` (enforced) and
  `09c_crm_ai_grants_open.sql`. They grant the same three objects. Both display views go to `account users` in both modes;
  `crm_ai_run_log` goes to the seven groups or, in `open` mode, to `account users`.
- **Caches, input views and `crm_ai_settings` stay ungranted in `open` mode.** No reason was found against it. Every region
  is already readable through the display views, and a direct read of a cache would show rows of old settings, older texts
  and earlier weeks, which FR-012 and FR-008 forbid showing. This is internal state, like bronze and silver.
- **The fill guard (FR-017)** asks the deployed function instead of a group: stop unless
  `retail_can_see_region(CAST(NULL AS STRING))` is true. In `enforced` mode that is true only for `retail-hq` (same
  identities as `is_account_group_member('retail-hq')`); in `open` mode it is true for everyone.
  - Rejected: the F9 and F10 switch (`access_mode` widget, default `enforced`). Those programs already had a group check.
    Here a switch would add a flag that the program trusts: set to `open` on an enforced deployment, a region identity
    would prune and fill from partial rows. The function follows what is really deployed.
- **The job graph** gets its own condition task after `crm_ai_setup`. Rejected: hanging the grant tasks on
  `access_is_open_apply`, which would mix an outcome dependency with a plain one, a combination F7b does not use.
- **Grants in the two `05c` notebooks** were rejected: the enforced one is pinned by hash, and W3 keeps F16 out of it.
- **Switching**: `open` to `enforced` leaves the `account users` grant on `crm_ai_run_log` until revoked by hand; the README
  revoke list of F7b gains that line. `enforced` to `open` adds the grant and leaves the group grants.
- **Data sent to the model** does not depend on the mode. What changes is who reads the output: every workspace user.
