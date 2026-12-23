# F17 gates

## Unverified items

No workspace step has run. No profile or workspace was named for this work.

| Gate | Check | Result |
| --- | --- | --- |
| L1 | `system.access.table_lineage` queryable (schema enabled, grant obtainable, columns of R1 present); smoke test on `gold_daily_sales` | NOT RUN |
| L2 | the warehouse runs the recursive queries | NOT RUN |
| L3 | pipeline steps of (b) and (c) recorded; file steps and internal objects | NOT RUN |
| L4 | plain views, metric view and reconciliation views recorded | NOT RUN |
| L5 | dashboard, Genie or other readers recorded | NOT RUN |
| L6 | forecast, feature and model outputs absent; search index | NOT RUN |
| L7 | Catalog Explorer recipe followed, screenshots taken | NOT RUN |
| L8 | a new engineer finishes the queries in under 15 minutes | NOT RUN |
| L9 | workspace stream plus `01c`; on a workspace without `retail-hq`, `01c` stops before creating a view | NOT RUN |
| SC-005 | a reader of README "Reading lineage" who did not write it answers the three questions | NOT RUN |

## Notes on the tasks closed as NOT RUN (implementation)

No Databricks profile was used, and no screenshot or query result was produced.

| Task | Gates | What is left |
| --- | --- | --- |
| T001 | L1 | run the smoke test of `docs/lineage/README.md` after one full `retail_daily` |
| T012 | L7 | follow the recipe, save the screenshots under `docs/lineage/` and replace the four pending lines |
| T013 | L2 to L6, L8 | run `src/10_lineage_walkthrough.sql` on a SQL warehouse and compare with `data-model.md` |
| T014 | L9 | workspace stream plus `01c`, then query (a); check `01c` on a workspace without `retail-hq` |

Offline checks say nothing about what Databricks records or whether its engine accepts the queries. The Catalog Explorer
labels in the recipe come from the documentation (research R7).

