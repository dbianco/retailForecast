# Review — plan — 2026-12-28

verdict: PASS

## Summary
The plan and its Phase 1 artifacts cover every F8 scope item and acceptance criterion, match the ten datasets in `src/03_dashboard_queries.sql`, `databricks.yml` and README on `nsandrin-clean`, keep actual tables apart from the F4–F6 designs, resolve the KPI mismatch the way FR-005 requires, supply the B/E/D/U/V operator checklist with every result pending, and track the forecast, CRM, metric view, CI secret and warehouse dependencies without claiming any verification; four non-blocking warnings remain for `/speckit-tasks`.

## Findings
- category: coherence
  severity: warn
  detail: The suggested order leaves CI red for as long as there is no workspace. Plan "Phase notes" step 1 says to write `tests/test_dashboard_definition.py` so that it "fails until the file exists", and step 2 adds the `resources.dashboards` entry with "C-B tests turn green except C-B1 (file existence)". The definition file can only come from operator stages B and E, which the same notes say stay "blocked/pending" until a workspace is available. Committing in that order would make F1's `test` job (`python -m pytest -q --cov`) fail. It would also make `bundle-validate` fail on the missing `file_path` (C-B1) for any trusted run that has secrets. Tasks should land the C-D tests and the `databricks.yml` dashboard entry in the same change as the exported file, or keep them uncommitted or explicitly marked as expected failures until E4. The tests must not silently skip on a missing file, because that would hide the gap.
- category: coherence
  severity: warn
  detail: There is a second header-versus-data mismatch that the plan does not record. The dataset 9 header in `src/03_dashboard_queries.sql` says "Widgets: bar chart of win_rate by industry, and a table of lost reasons", but dataset 9 returns `industry, region, won, lost, win_rate, avg_days_to_win` and has no `lost_reason` column. Contract C-D's widget table quietly gives dataset 9 only the bar chart and labels dataset 10's chart "(the lost-reasons table)". FR-003 requires "the widgets named in each dataset's header comment". The plan should record this the way R9 records the KPI mismatch: either reword the dataset 9 header (comment only, inside the already justified Touches expansion) or put the lost-reasons table explicitly on dataset 10. Otherwise checklist step B3 is ambiguous.
- category: coherence
  severity: warn
  detail: The artifacts disagree about which C-B rules the offline test covers. Plan part 5 and `quickstart.md` §1 say the test covers "C-D1 to C-D8 and C-B1 to C-B4". Research R10 says the module "covers contracts C-D1 to C-D8 and C-B4". Contract C-B marks C-B1 (file existence), C-B2 and C-B3 (text checks) as [test]. Tasks should use the C-B contract's list, C-B1 to C-B4 text checks, and R10 should be read as incomplete rather than as a narrower scope.
- category: gaps
  severity: warn
  detail: C-D3 says "The SQL file is split on its `-- Dataset N: <name>` headers", but the headers for datasets 2 and 3 end with "(uses the metric view)", and a B2B banner block sits between datasets 6 and 7. The splitter must take the name as the first token after the colon and must ignore banner comments, or the drift guard will mismatch names. This is an implementation detail for tasks, not a design gap. Separately, the CI pin is `databricks/setup-cli` v1.32.0 with `version: 1.32.0`, and support for `dataset_catalog`/`dataset_schema` at that version remains unproven. The plan tracks this correctly as pending (R2, checklist D3/V4) and escalates if the keys are rejected. Nothing here is fabricated.

## Checklist
- Coverage of F8 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
