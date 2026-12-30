# Review — specify — 2026-12-28

verdict: PASS

## Summary
The spec covers every F8 scope item and acceptance criterion, describes the ten datasets, `databricks.yml` and README accurately as they are on `nsandrin-clean`, and handles the KPI mismatch, the F4 to F6 planned-only objects, the operator checklist and the pending forecast, CRM and CI-secret dependencies. There are no blocking findings, only four warnings.

## Findings
- category: coherence
  severity: warn
  detail: Edge Cases, "Forecast or CRM data missing", says "Dataset 8 returns rows from retail sales even without CRM data, with empty B2B values." In `src/pipeline/crm_pipeline.sql` (lines 663-693), `gold_store_b2b_monthly` LEFT JOINs the B2B rows and applies `COALESCE(..., 0)` to `b2b_deals_won` and `b2b_new_monthly_contract_value`. Without CRM data, the combo chart therefore shows the B2B line at 0, not as empty. The plan and the operator checklist (FR-017 step 5) should say that zero B2B values in dataset 8 do not show that the CRM data is present, so an operator does not record the B2B page as verified from that widget.
- category: coherence
  severity: warn
  detail: SC-004 says "Exporting an unchanged dashboard twice yields an identical file ... (verifiable on the branch once the file exists)", and FR-006 asks for "a stable, human-readable layout so that an unchanged dashboard exported twice gives the same file". Exporting twice needs a workspace, so the first half of SC-004 cannot be checked on the branch. FR-019's list of pending items should include it, or SC-004 should be split into an operator-verified part (two exports are identical) and a branch part (the file is in its normalised layout). Whether the export is repeatable depends on the workspace tool, so the plan has to decide whether to add a normalisation step.
- category: coverage
  severity: warn
  detail: FR-005 requires correcting "the dataset 1 header comment" in `src/03_dashboard_queries.sql`. FR-015 may reduce that file to a pointer, and FR-020 may add tests. None of these files is in the F8 entry's "Touches" list (`databricks.yml`, new `src/dashboards/`, README). FR-020 asks the plan to justify extra files only for the offline checks. The plan should also record the `03_dashboard_queries.sql` change as an intended expansion of the "Touches" list. FR-013 and FR-020 already cover the CI workflow (no change) and tests.
- category: leakage
  severity: warn
  detail: The spec names platform-specific objects: "`databricks bundle deploy`", "`bundle-validate`", "`databricks.yml`", "SQL warehouse" (FR-009), "Databricks Free Edition" and "DuckDB" (Current State). The F8 entry itself is a tool-specific packaging feature ("Add it as a dashboard resource in `databricks.yml`"), and checklist note 2 justifies using these names as the user-facing objects of the feature. The requirements do not prescribe bundle syntax, export commands or a test framework. This is accepted as a warning, not a blocker.

## Checklist
- Coverage of F8 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
