# Review — plan — 2026-12-28

verdict: PASS

## Summary
The repaired plan covers every F5 scope item and acceptance criterion and resolves the round-1 blocker (R16 projects the F3 golden comparison onto the pre-F3 columns, which the local harness supports through `Pipeline.rows(table, columns=...)`). It also settles all five round-1 warnings, and only minor warn-level points remain for `/speckit-tasks`.

## Findings
- category: coherence
  severity: warn
  detail: The plan treats F3 as "current local code", but the F3 implementation is not committed on `nsandrin-clean`. `git status` shows `src/pipeline/crm_pipeline.sql` modified, `tests/pipeline/` (including `pipeline_harness.py`, `test_crm_deletes.py` and `fixtures/crm_pipeline_pre_f3.sql`) untracked, and `specs/003-detect-odoo-deletes/` untracked. The last commits are F2 only. Several F5 steps edit these same files: outline step 4 (crm_pipeline.sql, harness, `outputs()` in test_crm_deletes.py) and step 3 (odoo_extract.py, which carries F3's uncommitted `--reconcile` code). R13 sets the order relative to F4 ("order F5 after F4's notebook tasks"), but nothing sets it relative to F3. `/speckit-tasks` should state that the F5 pipeline and extractor tasks start only after F3's working-tree changes are committed or merged. Otherwise F5 edits mix into unreviewed F3 changes, and the F3 evidence that R16 protects ("frozen `crm_pipeline_pre_f3.sql` unchanged") has no baseline commit.
- category: coherence
  severity: warn
  detail: The backtest group definition differs from the spec wording. The spec says "stores with at least one contract active in the test window" (US3-2, FR-018, SC-002 "stores without contracts active in the backtest window"). The plan says "`with_contracts` = stores with at least one row in `b2b`" (research R11, contracts/forecast-lib.md, data-model.md §7). The plan's version is now defined consistently in one place, which settles round-1 warn 3. It also gives SC-002 its exact equality. Two cases still fall on different sides under the two definitions: a contract that is active but excluded (for example `no_price`), and one whose units round to 0. The plan explains the choice, but it does not list it as a spec deviation in the trace table or under "Open confirmations". Record it there, or reword it as an interpretation of FR-018, so that `/speckit-analyze` does not flag it later.
- category: coherence
  severity: warn
  detail: contracts/gold-demand-forecast.md guarantee 9 (and research R9 "Totals") says the total for (store, category, day) is the sum of `forecast_units`, and "The same holds for `forecast_p10` and `forecast_p90`". Summing per-product 10th/90th percentiles does not give the 10th/90th percentile of the category total. F4's comment warns only against summing over days. FR-017 requires only that totals keep `low ≤ point ≤ high`, which holds. Reword guarantee 9, or add a caveat to the table comment and the Genie bullet ("summed p10/p90 are a conservative band, not a percentile of the total"), so that consumers such as F6 safety stock do not read the summed band as an 80% interval.
- category: gaps
  severity: warn
  detail: Confirmations listed as non-blocking are still open. First, the four spec defaults (R1 additive, R9 category rows, R3 28-day price, R2 ongoing) have not gone through `/speckit-clarify`. Second, V-O1 (manual `ir.model.fields` and `ir.ui.view` creation through JSON-2 on Odoo 19 Community) has not been confirmed. The plan now schedules V-O1 as outline step 0 and stops before steps 2–7 if it fails, which handles the risk. Neither item blocks `/speckit-tasks`, but the tasks should keep step 0 as a gate ahead of the seed, extractor and pipeline tasks.

## Prior plan-review findings (reviews/history/plan-1/plan-review.md)
- Blocking (F3 golden tests): resolved. Research R16 and contracts/crm-pipeline.md project `outputs()` onto pre-F3 column lists read from the frozen golden run. Silver columns are appended after `odoo_write_date` (the last existing silver column, `crm_pipeline.sql:585`) and gold columns after `lost_reason`. A guard test checks that the existing columns are an unchanged prefix. The frozen SQL is unchanged, and no F3 assertion changes. This matches the local code: `Pipeline.rows` accepts `columns` (`pipeline_harness.py:318`), and `test_us1_1`'s `r[0]` and `gold_store_b2b_monthly` indexes stay valid because the projected tuples keep the pre-F3 order. The Source Code tree, Constitution Check and quickstart §1–§2 are updated.
- Warn (watermark monotonicity): resolved. R7 states it as a known limit, consistent with `new_watermark` (`odoo_extract.py:258-261`), and V-O4 is relaxed.
- Warn (signatures / group definition): resolved. R11–R13 now match contracts/forecast-lib.md, and the group is defined once (see the spec-wording note above).
- Warn (FR-014 test): resolved. Quickstart §2 has an FR-014 row (closed after the last sales day, production window, no cutoff).
- Warn (S07 carve-out): resolved. Both clauses are keyed on the drawn start vs 2026-10-01, S07 is excluded from the horizon fallback, and the order of application is fixed. The guarantees also cover the backtest window (cutoff 2026-11-02, `split_backtest` in `forecast_lib.py:131-135`).
- Warn (open confirmations / late V-O1): partly addressed. V-O1 is now step 0; the confirmations stay open (see above).

## Checklist
- Coverage of F5 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
