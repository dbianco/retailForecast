# F3 manual Databricks verification (T044)

**Status: PENDING OPERATOR. Template only. No check below has been run; every result field is empty.**

Run each check exactly as `quickstart.md` §4 describes (research R12). Pass conditions are in the quickstart §4 table and are not repeated here. Fill in every field from real output (copied text, not a summary). A failure is fixed and rerun; keep the failing record and add a new section for the rerun. T044 is done only when every check is `PASS`.

| Check | Result |
|---|---|
| V1 | _pending operator_ |
| V2 | _pending operator_ |
| V3 | _pending operator_ |
| V4 | _pending operator_ |
| V5 | _pending operator_ |
| V6 | _pending operator_ |
| V7 | _pending operator_ |
| V8 | _pending operator_ |

## V1: First pipeline update with the new SQL on empty `odoo_reconcile/snapshots/` and `approvals/` folders (R14)

- Date and time (UTC): _pending operator_
- Operator: _pending operator_
- Commit hash deployed: _pending operator_
- Pipeline id / update id(s): _pending operator_
- Snapshot id(s): _pending operator_

Commands and SQL run, with copied output:

```text
pending operator
```

`snapshot_not_held_back` event-log rows:

```text
pending operator
```

- Result (`PASS` / `FAIL`): _pending operator_
- Reason for any failure: _pending operator_

## V2: Lakeflow-only syntax on serverless

- Date and time (UTC): _pending operator_
- Operator: _pending operator_
- Commit hash deployed: _pending operator_
- Pipeline id / update id(s): _pending operator_
- Snapshot id(s): _pending operator_

Commands and SQL run, with copied output:

```text
pending operator
```

`snapshot_not_held_back` event-log rows:

```text
pending operator
```

- Result (`PASS` / `FAIL`): _pending operator_
- Reason for any failure: _pending operator_

## V3: SC-003 timing against the local Docker Odoo: `python odoo/odoo_extract.py --reconcile --out ./extract`

- Date and time (UTC): _pending operator_
- Operator: _pending operator_
- Commit hash deployed: _pending operator_
- Pipeline id / update id(s): _pending operator_
- Snapshot id(s): _pending operator_

Commands and SQL run, with copied output:

```text
pending operator
```

`snapshot_not_held_back` event-log rows:

```text
pending operator
```

- Result (`PASS` / `FAIL`): _pending operator_
- Reason for any failure: _pending operator_

## V4: SC-001 end to end: delete one opportunity, `--reconcile --volume ...`, refresh

- Date and time (UTC): _pending operator_
- Operator: _pending operator_
- Commit hash deployed: _pending operator_
- Pipeline id / update id(s): _pending operator_
- Snapshot id(s): _pending operator_

Commands and SQL run, with copied output:

```text
pending operator
```

`snapshot_not_held_back` event-log rows:

```text
pending operator
```

- Result (`PASS` / `FAIL`): _pending operator_
- Reason for any failure: _pending operator_

## V5: Held-back path: hand-uploaded complete snapshot lacking more than 10% of V4's ids

- Date and time (UTC): _pending operator_
- Operator: _pending operator_
- Commit hash deployed: _pending operator_
- Pipeline id / update id(s): _pending operator_
- Snapshot id(s): _pending operator_

Commands and SQL run, with copied output:

```text
pending operator
```

`snapshot_not_held_back` event-log rows:

```text
pending operator
```

- Result (`PASS` / `FAIL`): _pending operator_
- Reason for any failure: _pending operator_

## V6: Frozen verdict: daily extract that adds records, then two refreshes (one full refresh of the CRM tables)

- Date and time (UTC): _pending operator_
- Operator: _pending operator_
- Commit hash deployed: _pending operator_
- Pipeline id / update id(s): _pending operator_
- Snapshot id(s): _pending operator_

Commands and SQL run, with copied output:

```text
pending operator
```

`snapshot_not_held_back` event-log rows:

```text
pending operator
```

Additional record (plan-review warning 4; research R17 residual risk): one pipeline refresh started while a second snapshot file is being uploaded, and the `crm_reconcile_snapshot_status` rows after it:

```text
pending operator
```

- Result (`PASS` / `FAIL`): _pending operator_
- Reason for any failure: _pending operator_

## V7: Approval: `--approve-snapshot <V5 id> --volume ...`, then refresh, then a second refresh

- Date and time (UTC): _pending operator_
- Operator: _pending operator_
- Commit hash deployed: _pending operator_
- Pipeline id / update id(s): _pending operator_
- Snapshot id(s): _pending operator_

Commands and SQL run, with copied output:

```text
pending operator
```

`snapshot_not_held_back` event-log rows:

```text
pending operator
```

- Result (`PASS` / `FAIL`): _pending operator_
- Reason for any failure: _pending operator_

## V8: Restore after the deliberate V7 approval: real `--reconcile --volume ...` and refresh

- Date and time (UTC): _pending operator_
- Operator: _pending operator_
- Commit hash deployed: _pending operator_
- Pipeline id / update id(s): _pending operator_
- Snapshot id(s): _pending operator_

Commands and SQL run, with copied output:

```text
pending operator
```

`snapshot_not_held_back` event-log rows:

```text
pending operator
```

- Result (`PASS` / `FAIL`): _pending operator_
- Reason for any failure: _pending operator_
