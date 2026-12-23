# Feature Specification: Open access mode (workspaces without account groups)

**Feature Branch**: `feature/F7b-open-access-mode`

**Created**: 2026-12-23

**Status**: Completed (2026-12-23), workspace gates pending

**Input**: User description: "F7b. Open access mode (workspaces without account groups)" (full text: `docs/plan.md`, section F7b). Background: gate G1 of F7 failed on Free Edition on 2026-12-22 (`specs/008-region-row-filters/gates.md`).

## User Scenarios & Testing *(mandatory)*

The user is the demo owner or a tutorial reader who has only a Free Edition workspace. It has no account console, so account-level groups cannot exist there.

### User Story 1 - Deploy and run the whole demo without groups (Priority: P1)

The owner deploys the bundle with `access_mode=open` (through the target `open` of FR-016, which also sets `dashboard_readers`) and runs `retail_daily` from the first task to the last, including everything added after F7 (customer health, review sync inputs, the F14 feature table).

**Why this priority**: Today F7, F9, F10 and every task after `apply_access` are merged but cannot be deployed on the only workspace available. This story unblocks all of them.

**Independent Test**: Deploy in `open` mode and run `retail_daily`; every task succeeds and the tables hold rows.

**Acceptance Scenarios**:

1. **Given** a workspace with no account groups, **When** the bundle is deployed with `access_mode=open` and `retail_daily` runs, **Then** the access-function task and the access-apply task succeed and no later task stops for lack of a group.
2. **Given** the run finished, **Then** `gold_customer_health` exists and has rows, and `gold_demand_forecast` has 13 440 rows.
3. **Given** the run finished, **When** a user who does not own the tables queries one of them, **Then** the query returns rows.
4. **Given** the workspace refuses a row filter or mask clause on a pipeline table (gate G7), **Then** the refusal is recorded with its evidence as a failure of this feature and is not worked around.

---

### User Story 2 - Be told plainly that nothing is restricted (Priority: P1)

A reader of the README or CLAUDE.md learns, in plain words, that `open` mode has no regional access control, is for demos and tutorials only, and makes every table readable by every workspace user.

**Why this priority**: A mode that silently drops access control is a security risk if it is mistaken for the real thing.

**Independent Test**: Read the two documents; each states the three facts without needing other pages.

**Acceptance Scenarios**:

1. **Given** the README, **When** the reader looks for the access mode, **Then** it states the default, the `open` value, the lack of regional control and the demo-only purpose.
2. **Given** CLAUDE.md, **Then** the F7 section carries the same warning so later work does not assume enforcement in `open` mode.

---

### User Story 3 - Switch an open deployment to enforced later (Priority: P2)

On a workspace that does have the groups, the owner redeploys the same bundle with `access_mode=enforced` and the demo carries on with regional rules, without regenerating or reloading any data.

**Why this priority**: It keeps `open` a stepping stone rather than a fork of the demo.

**Independent Test**: With the groups present, redeploy in `enforced` mode over an `open` deployment and compare table contents before and after.

**Acceptance Scenarios**:

1. **Given** an `open` deployment, **When** the bundle is redeployed in `enforced` mode, **Then** the three access functions regain their enforcing behaviour and the seven group grants are made.
2. **Given** that switch, **Then** no table is recreated or reloaded and row counts are unchanged.

---

### User Story 4 - Enforced mode is untouched (Priority: P1)

A workspace that has the groups and keeps the default behaves exactly as before F7b.

**Independent Test**: Existing F7 tests pass, with only the job-graph assertions and the dashboard-readers assertion extended (the latter reads the default of the new variable instead of the raw permissions list), and the default value of the variable is `enforced`.

**Acceptance Scenarios**:

1. **Given** no `access_mode` value is supplied, **Then** the bundle behaves as it did before this feature, including the `retail-hq` membership assertion and the group grants.

### Edge Cases

- A value other than `enforced` or `open` is supplied: the deploy or the task fails with a message naming the two valid values; it never falls back silently.
- `open` mode is applied over tables already carrying row filters: the filters stay attached and now allow every row.
- A switch from `enforced` to `open`: the group grants made earlier are left in place and the `account users` grants are added; the documents say that this widens access.
- The deploying identity is not in `retail-hq` (F14's deploy-identity check, F9's HQ rule): see Open Questions.
- A switch from `open` back to `enforced`: the `account users` grants made in open mode stay until revoked by hand, and the filtered tables then show those users no rows; the README documents both directions of the switch (task in `tasks.md`).
- A workspace in `open` mode that later gains groups but is not switched: it stays open; the mode is never inferred from the workspace.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The bundle MUST expose a variable `access_mode` with the values `enforced` and `open`; the default MUST be `enforced`.
- **FR-002**: An invalid `access_mode` value MUST stop the run with a message that names the valid values.
- **FR-003**: In `open` mode the access-functions task MUST create `retail_can_see_region`, `retail_can_see_any_region` and `retail_mask_email` with the same names and signatures as in `enforced` mode.
- **FR-004**: In `open` mode both visibility functions MUST return true for every input, and the mask function MUST return its input unchanged.
- **FR-005**: In `open` mode the access-functions task MUST NOT assert membership of `retail-hq` or of any other group.
- **FR-006**: The pipeline SQL, every row filter and mask clause, and every table definition MUST stay identical in both modes.
- **FR-007**: In `open` mode the access-apply task MUST grant `SELECT` object by object to `account users`, never on the schema or volume, and MUST NOT grant to the seven `retail-*` groups.
- **FR-008**: In `open` mode the access-apply task MUST still run every completeness check that does not depend on groups, and MUST skip those that do.
- **FR-009**: In `enforced` mode every function body, assertion, grant and check MUST remain as they are today.
- **FR-010**: The README and CLAUDE.md MUST state that `open` mode has no regional access control, is for demos and tutorials only, and makes every table readable by every workspace user.
- **FR-011**: Switching a deployment from `open` to `enforced` MUST need no data change: no table recreated, no reload.
- **FR-012**: Each task that checks or uses the `retail-hq` rule (F14's deploy-identity check, F9's HQ rule) MUST have a defined behaviour in `open` mode, recorded in the plan.
- **FR-013**: The README MUST record the result of the gate run: `gold_customer_health` exists with rows, `gold_demand_forecast` has 13 440 rows, and a query by a non-owner returns rows.
- **FR-014**: Anything the workspace refuses (G7 included) MUST be recorded as a failure with evidence, without a workaround.
- **FR-016**: An open deploy needs a second value, `dashboard_readers`, because the dashboard resource names the seven groups and the deploy would fail on them; its default MUST stay the seven groups. A complex variable cannot be set from the command line, so the bundle MUST provide a target `open` that sets both values and shares its state path with `dev`, and the deployment contract MUST give the exact command (`-t open`).
- **FR-015**: Creating or emulating groups, and making F9's app enforce regions without groups, are out of scope.

### Key Entities

- **Access mode**: the deployment-wide setting, `enforced` or `open`, chosen at deploy time.
- **Access functions**: the three functions that every row filter and mask calls; their bodies depend on the mode, their signatures do not.
- **Grant set**: the readers of each object, seven groups plus nothing in `enforced` mode, `account users` only in `open` mode.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a workspace with no account groups, `retail_daily` finishes with every task successful in `open` mode.
- **SC-002**: After that run, `gold_customer_health` has at least one row and `gold_demand_forecast` has exactly 13 440 rows.
- **SC-003**: A non-owner user's query on a gold table returns rows (above 0).
- **SC-004**: With the default value, the existing access-control tests pass, except two groups of assertions of `tests/test_access_control_sql.py`, which are extended: the job graph (which task needs which) and the dashboard readers (the permissions list becomes a bundle variable, so the test reads the variable's default, which must still be the seven groups). No assertion about a function body, a grant or a check message changes, and the enforced files are unchanged by blob hash.
- **SC-005**: A reader finds the no-regional-control warning in the README and in CLAUDE.md in under one minute, in both places.
- **SC-006**: Switching to `enforced` on a workspace with groups changes no row count in any table.

## Assumptions

- The workspace-level `users` group is reached through the `account users` grant on Free Edition.
- The mode is a deploy-time setting, not detected from the workspace.
- Existing local SQL tests can run the open-mode function bodies and the grant list the same way they run the enforced ones.
- Verification needs the real Free Edition workspace; if it cannot be run, tasks are ticked `NOT RUN` with a pointer to the gates file, as in earlier features.

## Risks

- Mistaking `open` for a secure mode: mitigated by FR-010.
- G7 (row filter or mask on pipeline tables) may be refused on Free Edition even in `open` mode; then the gate fails and is recorded.
- Grants to `account users` may behave differently from the documentation on Free Edition.

## Open Questions

- How does F14's deploy-identity check (deployer must be in `retail-hq`) behave in `open` mode: skipped, or replaced by another rule? To settle in the plan.
- How does F9's `retail-hq` rule behave in `open` mode, given the app reads with the user's token and sees every store?
- Is `WITH ROW FILTER` on pipeline materialized views accepted on Free Edition at all (gate G7 of F7, never run)?
