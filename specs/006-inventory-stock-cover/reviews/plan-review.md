# Review — plan — 2026-12-21

verdict: PASS

## Summary
The plan covers every point of the F6 entry and agrees with the spec on the main decisions, but it leaves a few simulation and test details undefined or inconsistent with the research, data model and contracts, which the tasks stage should settle.

## Findings
- category: coherence
  severity: warn
  detail: Plan D1 adds an extra "day after every stock-out" delivery and forces `units_delivered` to zero on stock-out days. research.md R1, data-model.md (rules) and contracts/inventory_csv.md describe neither rule; they only say the stock-out closing of 0 "wins over any delivery". Update those artifacts or note D1 as the authority so tasks and tests do not follow two versions.
- category: gaps
  severity: warn
  detail: D1 does not say what happens when the day-after-stock-out delivery coincides with a regular 3/4/5-day delivery ("inserted independently"), since `units_delivered` is a single column. It also does not cover a stock-out on the day after a stock-out (about 30 expected cases across 335,520 rows). The generator task needs a rule (sum the two, or the larger) and a test for it.
- category: coherence
  severity: warn
  detail: Spec Assumptions say "If the 90th percentile column is missing, the suggestion is not produced". Plan D7 (and research R8) instead read `forecast_p90` unconditionally and let the view fail loudly. This is a defensible and documented deviation, but the plan's Complexity Tracking lists only D4 as a spec deviation. Add D7, or amend the spec assumption.
- category: gaps
  severity: warn
  detail: contracts/dashboard_dataset_11.md requires a DuckDB test that runs the query against "the committed `data/inventory/` and `data/sales/` fixtures" and asserts the top-10 rows. Cover also needs a `gold_demand_forecast`, and D7 mentions an "F4-shaped fixture". The plan's Source Code section lists no forecast fixture (only `tests/fixtures/` exists today) and no change to `tests/sql_harness.py` for loading one. Name the fixture and where it comes from.
- category: coherence
  severity: warn
  detail: The same contract says "CI re-generates the sample with `python src/01_generate_data.py ./data` and diffs it against the committed CSVs", but the plan changes no CI file (`.github/workflows/ci.yml` has no such step) and its structure list omits `.github/`. Either add the CI step to the plan or drop the claim from the contract. The structure tree also omits `contracts/dashboard_dataset_11.md`, which exists.
- category: gaps
  severity: warn
  detail: D8 says the `stock_cover` job task runs on serverless notebook compute without a warehouse. That is plausible and follows the `00_setup.sql` pattern, but it has not been confirmed in a workspace. The README "First real-env dry-run" task should cover it along with the alert (R6), since both sit on unverified Free Edition behaviour.
- category: coverage
  severity: warn
  detail: F6 "Touches" lists the new dashboard dataset and the README data model. The plan covers both and also lists `genie/genie_space_setup.md`. The generator entry point `src/01_generate_data.py` is covered. Plan Summary names `bronze_inventory`; F6 only asks for `silver_inventory`. This is extra, not missing, and is consistent with the existing bronze/silver pattern.

## Checklist
- Coverage of F6 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
