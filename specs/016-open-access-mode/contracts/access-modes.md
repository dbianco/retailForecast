# Contract: access modes

Applies to `src/05_access_control.sql` and `src/05_access_control_open.sql`, `src/05c_apply_access.sql` and `src/05c_apply_access_open.sql`.

## Functions

Both modes define, in `workspace.retail_demo`, exactly: `retail_can_see_region(region STRING)`, `retail_can_see_any_region(regions ARRAY<STRING>)`, `retail_mask_email(email STRING)`, with the return types of [data-model.md](../data-model.md). The open file contains no call of `is_account_group_member` and no assertion. Every row filter and mask clause in `src/pipeline/*.sql` and `05c*` names these functions and no other.

## Apply notebooks

- Cells outside the two swapped sections are identical in `05c_apply_access.sql` and `05c_apply_access_open.sql` (a test enforces this).
- The open file grants `SELECT` object by object, only to `` `account users` ``, never on the schema or volume, and names no `retail-*` group.
- The open file keeps the F15 coverage assertions and the revenue check of `gold_store_b2b_monthly` against `gold_daily_sales` (with a message that names no group), and drops the two assertions whose text mentions `retail-hq` (the store count and the rows with a store but no region).
- Both files stay safe to repeat.

## Messages

`access_mode must be 'enforced' or 'open'` (check notebook). The enforced assertion message `Pipeline owner must be in retail-hq` is unchanged.

## Warning text (README and CLAUDE.md, FR-010)

Plain words, in both places, without needing another page: `open` mode has **no regional access control**; it is for demos and tutorials only; every table is readable by every workspace user. CLAUDE.md also says later work must not assume enforcement while `access_mode` is `open`, and that the F9 app then shows every store.
