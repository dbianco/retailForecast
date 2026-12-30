# Contract — pipeline tables (`src/pipeline/crm_pipeline.sql`)

Phase 1 output for [plan.md](../plan.md). These are the tables that analysts, Genie, the dashboard and operators can rely on. The formulas are in [data-model.md §3–6](../data-model.md).

## Published tables

| Table | Type | Status | Consumers |
|---|---|---|---|
| `bronze_odoo_ids` | streaming table | new | pipeline only; operators for troubleshooting |
| `bronze_odoo_snapshot_approvals` | streaming table | new | pipeline; audit of approvals |
| `crm_reconcile_settings` | materialized view | new | operators: versioned threshold and margin, one row per `effective_from` (research R16) |
| `crm_reconcile_snapshot_status` | materialized view | new | **operators**: where held-back and ignored snapshots are shown (research R9) |
| `deleted_crm_records` | materialized view | new | analysts, sales managers: why a record vanished (FR-019) |
| `silver_crm_opportunities` | materialized view | changed: excludes deleted records | unchanged columns |
| `dim_crm_customer` | materialized view | changed: excludes deleted records | unchanged columns |
| `gold_crm_opportunities`, `gold_store_b2b_monthly` | materialized views | logic unchanged, rows follow silver | dashboard, Genie |

Temporary views (not published): `crm_lead_latest`, `res_partner_latest`, `crm_deleted_ids`. Any other intermediate the implementation needs, such as per-snapshot missing ids, is also a temporary view.

## `crm_reconcile_snapshot_status`

There is one row per snapshot found in `bronze_odoo_ids`, complete or not. Columns are listed in data-model §4.4. Contracted values:

| `status` | Meaning | Removes records? |
|---|---|---|
| `applied` | the deciding snapshot of its model | yes, those it detects |
| `superseded` | an older snapshot that was never held back | no longer decides; its detections keep their dates |
| `held_back` | newer than the deciding snapshot, and exceeds the threshold or follows one that did, with no approval of it or a later snapshot | no |
| `bypassed` | was held back, then a later snapshot was approved; never applied, no longer awaiting review | no, and creates no audit rows |
| `out_of_order_ignored` | complete, but reached the volume after a newer snapshot of the same model (research R17) | no; its ids still protect records from removal |
| `incomplete_ignored` | fails the completeness rules | no, never |

### Threshold verdict (frozen)

The threshold columns `threshold_basis`, `threshold_count`, `threshold_base` and `threshold_share` are computed only from immutable evidence (data-model §4.2):

| `threshold_basis` | Applies to | `threshold_count` | `threshold_base` |
|---|---|---|---|
| `previous_snapshot` | every ordered complete snapshot except the first of its model | ids listed by `predecessor_snapshot_id` and absent from this snapshot | the predecessor's `actual_count` |
| `lakehouse_first` | the first ordered complete snapshot of its model | lakehouse records whose earliest known version was written before `started_at − clock_margin` and whose id is absent | this snapshot's `actual_count` |

The settings columns show the `crm_reconcile_settings` row in force at `started_at`.

Contracted guarantee: **a snapshot in `held_back` leaves that status only through an approval row naming it or a later ordered complete snapshot of the same model.** Lakehouse growth, record edits, late record versions, late or duplicate snapshot files, pipeline reruns, full refreshes and settings changes never release it. For settings changes this holds provided every new settings row has an `effective_from` later than its deployment (research R16); a backdated row re-judges snapshots that started after it, and can release one (pinned by `test_f8b_backdated_settings_row_documented`). This mirrors the re-upload rule in [snapshot-files.md](./snapshot-files.md): the guarantee relies on operators following the rule. The only status change that happens without an operator is towards `held_back`: a first snapshot (`lakehouse_first`) turns `held_back` when record versions written before it started arrive late and push it over the threshold; its `reason` states the `lakehouse_first` measure.

- **Expectation:** `snapshot_not_held_back EXPECT (status <> 'held_back')`, warn-only.
- **Comment:** "One row per Odoo id snapshot: whether it was applied, held back for operator review (approve it with odoo_extract.py --approve-snapshot) or ignored as incomplete."

Operator query, documented in the README:

```sql
SELECT model, snapshot_id, started_at, status, reason, threshold_basis, predecessor_snapshot_id,
       threshold_count, threshold_base, threshold_share, max_removal_share, held_by_snapshot_id, is_approved
FROM workspace.retail_demo.crm_reconcile_snapshot_status
ORDER BY model, started_at DESC;
```

## `deleted_crm_records`

There is one row per `(model, record_id)`. Columns are listed in data-model §5.2.

- Rows come only from `applied` or `superseded` snapshots.
- **Table comment:** "Odoo opportunities and companies removed from the CRM tables because the latest applied id snapshot no longer lists them. For res.partner, removal_reason = deleted_or_left_scope: the company was deleted in Odoo or is no longer a company."
- **`removal_reason` column comment:** "deleted (crm.lead): the record no longer exists in Odoo. deleted_or_left_scope (res.partner): deleted, or no longer flagged as a company in Odoo, which is outside the extract's scope."
- **`is_deleted`:** true while the record is excluded. False once a later complete snapshot lists it again (restored) (FR-021).

## Behaviour guarantees

| Guarantee | Requirement |
|---|---|
| No complete snapshot for a model, so nothing is removed for it, and the tables equal the pre-F3 output | FR-022, US1-4 |
| A snapshot listing every lakehouse record of a model, so nothing is removed | US1-3 |
| Archived records stay, with their archived status | FR-018, SC-002 |
| Records changed after `started_at − clock_margin` are never removed by that snapshot | FR-014, SC-005 |
| Incomplete, empty or over-threshold snapshots remove nothing until approved | FR-012, FR-015, SC-004 |
| A held-back snapshot is never released without an approval naming it or a later snapshot (frozen verdict above) | FR-015, FR-016, US2-5, US2-6 |
| Out-of-order and bypassed snapshots never remove records and never date an audit row | FR-013, FR-020 |
| `detected_at` of an audit row does not change on reruns, full refreshes, lakehouse growth, edits of other records or later snapshots that also lack the record | FR-020, US3-2 |
| Bronze record tables are never altered | FR-023 |
| Gold tables need no logic change | FR-017 |

## Lakeflow syntax used

- `CREATE OR REFRESH STREAMING TABLE … AS SELECT … FROM STREAM read_files(…, schema => '…')`
- `CREATE OR REFRESH MATERIALIZED VIEW name (CONSTRAINT … EXPECT (…)) COMMENT '…' AS …`
- `CREATE TEMPORARY VIEW name AS …`

The query bodies stay in the SQL subset that DuckDB also runs (research R12). The statements pass `sqlfluff lint src` (dialect `databricks`, rules LT01 and LT02).
