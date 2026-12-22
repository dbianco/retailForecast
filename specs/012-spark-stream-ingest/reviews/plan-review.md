# Review — plan — 2026-12-22

verdict: PASS

## Summary
The plan covers the F12 entry and the coordinator decisions with no blocking contradiction, but it leaves some workspace-path and verification details to settle in tasks.md.

## Findings
- category: gaps
  severity: warn
  detail: In "Reconciliation and access", `01c_stream_reconciliation.sql` is run "by a `retail-hq` member" and creates views over `bronze_sales_stream`, then grants that table to `retail-hq`. "Identity and security" says the pipeline's service principal owns the table. Membership of `retail-hq` gives no Unity Catalog privilege, so the runner may have neither `SELECT` (to create the views) nor the right to `GRANT` on the table. State the privilege the runner needs (for example `MANAGE` or schema ownership, plus `SELECT` on the table and `silver_sales`) as a prerequisite in tasks and quickstart. The path ships NOT RUN, so no test would catch this (FR-015).
- category: coherence
  severity: warn
  detail: The T001 table adds "from it, the Confluent hosts are reachable" to part (a), and "If (a) fails: build the fallback (continuous job looping `availableNow`...)". D4(a) in the spec only tests that a continuous pipeline stays running. A reachability failure would not be fixed by a job on the same serverless network; the plan's own "Free Edition check" says the workspace path then "cannot run on Free Edition". Record the two results separately and build the fallback only when the continuous pipeline is rejected.
- category: gaps
  severity: warn
  detail: "`make f12-reconcile` runs the same `SELECT` in local Spark over the local table and the CSVs", but per data-model.md the view takes `region` from `dim_store` and filters with `retail_can_see_region(region)`, neither of which exists locally. SC-003 and the amended F12 acceptance ("with the view's SQL") rest on this. Say how the comparison SQL is shared without those two parts and how the DuckDB tests exercise the same text.
- category: gaps
  severity: warn
  detail: "Ingest" gives `startingOffsets=earliest` only for the local runner; the workspace bullet and the configuration contract do not set it. A streaming Kafka read defaults to `latest`, so unless the shared options in `stream_ingest_lib.py` set it, events published before the first workspace start would be skipped. State it for both paths.
- category: gaps
  severity: warn
  detail: "Modified" says `.github/workflows/ci.yml` will "also validate `stream/`", but `stream_service_principal` has "no default" (contracts/configuration.md). The plan does not say what value CI passes to `databricks bundle validate`.
- category: coverage
  severity: warn
  detail: SC-005 ("sees events in the local table within 15 minutes following the documentation") is addressed by neither the plan nor any quickstart check (V1-V11), although the first local run downloads jars (research.md R4). Add a timed check or record it as not measured.

## Checklist
- Coverage of F12 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
