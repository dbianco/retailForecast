# Review — tasks — 2026-12-21

verdict: PASS

## Summary
tasks.md covers every point of the F6 entry and all FR/SC items, settles the plan-review warnings, and has no blocking contradiction with prior artifacts; a few test-fixture and test-selection details need care at implementation time.

## Findings
- category: gaps
  severity: warn
  detail: T022 asserts the top-10 rows of dataset 11 "against the committed `data/inventory/`, `data/sales/` and the T005 forecast fixture", and the contract expects one row per store and product (480). T005 only defines a small forecast fixture ("a few store×product pairs over 10+ days"), and its dates must fall after the latest committed inventory date. As written, the fixture cannot produce 480 rows or a meaningful top-10. State that T022 needs a full-grid forecast fixture aligned to the committed inventory's last date (or built from the committed sales), or narrow the assertion to the small fixture.
- category: gaps
  severity: warn
  detail: The "Independent Test" commands use `pytest tests/test_stock_cover_sql.py -k cover` (T012, T014). `-k` also matches the module name `test_stock_cover_sql`, so `-k cover` selects every test in the file, not only the US2 tests. Use distinct name markers (e.g. `-k "cover and not order and not alert"`) or pytest markers/classes per story.
- category: coverage
  severity: warn
  detail: FR-016 / spec Edge Case ("cover uses retail forecast units only; B2B excluded") is handled only by a README note (T027) and by T013 reading retail `forecast_units`. No test checks that `forecast_total` or B2B columns in the forecast fixture do not change cover. Consider adding one assertion to T012.
- category: coverage
  severity: warn
  detail: Spec Edge Case "injected bad rows must not generate negative or orphan stock rows" is covered only through T007's "no bad-row counterparts" row-count check. An explicit check that every inventory row's store/product/date maps to a clean sales grid cell would make it testable.
- category: coherence
  severity: warn
  detail: Plan D6 says the bundle `alerts` resource is added only if `databricks bundle validate` accepts it, but T020 (which runs validate) adds only the `stock_cover` task; the alert resource is attempted in T021 after deploy. The fallback is decided and recorded, so this is not blocking, but T020 should say whether validate is also run with the `alerts` resource so the plan's condition is actually checked before deploy.
- category: gaps
  severity: warn
  detail: T021 requires the user's `databricks auth login` and a workspace deploy. It is correctly marked as needing confirmation, but it blocks "implementation closes" (T031) and the README fallback text in T027 depends on its outcome. Say what happens if no workspace is available (record as not run, keep fallback wording).

## Checklist
- Coverage of F6 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
