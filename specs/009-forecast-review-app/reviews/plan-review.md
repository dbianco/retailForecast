# Review — plan — 2026-12-21

verdict: PASS

## Summary
The plan and its design artifacts cover the F9 entry and the spec with no blocking contradiction, but the workspace gates and a few failure paths need to be carried into the tasks.

## Findings
- category: gaps
  severity: warn
  detail: plan.md Summary says "Implementation is blocked on gates G1 to G5", and research.md records that G1 (user authorization on Free Edition) is unconfirmed and nothing has run in a workspace; F9 and `docs/plan.md` ("Free Edition check") depend on the answer. Task breakdown can proceed, but the tasks must put the gates first and state who runs them and with what (a chosen workspace profile, a deployed trial app, the `retail-*` groups, non-admin test users).
- category: coherence
  severity: warn
  detail: research.md says that if G1, G2 or G3 fails "the bundle resources of F9 are not added to the default deployment", but contracts/deployment-and-sync.md and plan.md put them straight into `databricks.yml`, add `sync_approvals` to `retail_daily` and change `05c_apply_access.sql`, with no target, flag or separate file that would leave them out. Name the mechanism, or say that the F9 bundle changes are only written after the gates pass.
- category: gaps
  severity: warn
  detail: The registered catalog "shows unfiltered records" (research.md, Known risks) and relies on "no grants" by default. No gate, `05c` check or quickstart.md row verifies that a regional or non-group user cannot query `<review_catalog>.forecast_review.change_record` or `approved_line`. plan.md documents the F7 exception only for direct Postgres access. Add that check, since FR-002 and SC-006 and the CLAUDE.md row-filter rule depend on it.
- category: gaps
  severity: warn
  detail: contracts/deployment-and-sync.md says "Source view missing (the app never started): prints so and succeeds", while research.md, Known risks, says "Unity Catalog caches Lakebase metadata; the first sync after the schema is created may not see it". Together an approved line can be skipped by a sync that reports success, against SC-005 ("exactly once ... after one sync"). Refresh the catalog metadata before reading, or cover this in G3.
- category: coherence
  severity: warn
  detail: spec.md Edge Cases says "The same request is submitted twice (double click, retry): one record results". In contracts/review-service.md, two concurrent submits can both pass step 4, and step 8 then "maps to `LineChanged` or `AlreadyApproved`", so the user is told of a conflict with their own request. On a unique violation of `request_id`, return the stored record. Also, step 3 runs before step 4, so a retry after a new forecast run can get `InvalidInput` for a change that was saved.
- category: gaps
  severity: warn
  detail: SC-001 narrows F9's "loads one store's forecast in under 2 seconds" to 95% of warm loads; research.md notes that "the specify review asked for this to be accepted explicitly" but records no acceptance. FR-003 and FR-007 likewise "remain open to change". The coordinator should confirm the three before implementation.

## Checklist
- Coverage of F9 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
