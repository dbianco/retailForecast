# Review — tasks — 2026-12-28

verdict: PASS

## Summary
tasks.md covers every F8 scope item and acceptance criterion. It stays coherent with the spec, plan, research, data model, contracts and quickstart, and resolves all four plan-review warnings. It records the 4-counter / 2-change-column KPI mismatch, keeps actual Part A tables apart from planned F4–F6 objects, and carries the B/E/D/U/V operator checklist. Forecast, CRM, metric-view, CI-secret, warehouse-lookup and CLI dependencies are tracked as pending, with no fabricated verification. Four non-blocking warnings remain for implementation.

## Findings
- category: coherence
  severity: warn
  detail: T041 expects no `https://` matches "apart from README's existing generic `https://<your-workspace-url>` placeholder text". On `nsandrin-clean`, README has no such placeholder. Its two `https://` hits are line 5 (the shared-doc link) and line 205 (the Databricks Free Edition docs link). The `https://<your-workspace-url>` placeholder is in the header comment of `databricks.yml`. As written, T041 will report unexpected matches in README and miss the `databricks.yml` exception. Fix: change the exception list to the README links at lines 5 and 205 plus the `databricks.yml` comment, or limit the `https://` grep to `src/dashboards/`, which is what C-D7 actually requires.
- category: gaps
  severity: warn
  detail: T009's C-D6 check says "every dataset name is referenced by at least one widget query". In an exported `.lvdash.json`, widget queries refer to a dataset through its internal `name` key, not its `displayName`. C-D2 and T007 use `displayName` for the ten C-D2 names. If the test compares widget references with `displayName`, it will fail on a correct export. T009 should map each widget's dataset reference to `datasets[].name`, then to `displayName`, before checking usage. The contract C-D6 page grouping (pages 1–4 / 5–6 / 7–10) is also only operator-checked (V1), which T009 should say.
- category: coherence
  severity: warn
  detail: The dependency for T030 (checklist E5) does not match the checklist. In "Dependencies & Execution Order", Phase 4 says "stage U (T029) and E5 (T030) need T023". In contract C-O, E5 re-exports "the **unchanged** draft" from the build workspace (E1 to E3). That depends on the T019/T020 draft, not on the clean-workspace deploy in T023. Fix: make T030 depend on T020 and the build workspace.
- category: coherence
  severity: warn
  detail: The landing order and the expected diff are only partly consistent. The invariant holds back only the test module, the `databricks.yml` dashboard entry and the definition file until E4. But T016 adds the README sentence "the definition lives in `src/dashboards/retail_sales_and_demand.lvdash.json` and is deployed by the bundle", and T017/T018 describe the bundle deploying the dashboard. If those README edits landed separately, README would describe a file that does not exist yet. Also, T022 lists the definition file, test module, `databricks.yml`, the two comment rewordings and the README edits as the change set, while checklist step E6 still expects "one new file". Tasks should hold the README dashboard-from-bundle edits (T016 second bullet, T017, T018) in the same landing change. T034 should align the E6 wording with T022.

## Checklist
- Coverage of F8 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
