# Feature Specification: Unity Catalog Lineage Walkthrough

**Feature Branch**: `feature/F17-uc-lineage-walkthrough`

**Created**: 2026-12-23

**Status**: Completed (2026-12-23), workspace gates pending

**Input**: User description: "F17. Unity Catalog lineage walkthrough" (full text: `docs/plan.md`, section F17, and its Free Edition smoke test in the same file).

## User Scenarios & Testing *(mandatory)*

The user is an onboarding engineer who has the retail demo running in a workspace and wants to know what a change to one table would affect. "Lineage" means the platform's own record of which object was read to write which other object, and by what. It is per object and per run, never per row: nobody traces an individual sale.

### User Story 1 - Know whether the platform records lineage here (Priority: P1)

Before anything else is written, the engineer runs a smoke test on the existing `gold_daily_sales` table: ask the platform's lineage record for what feeds it and what reads it.

**Why this priority**: Whether lineage records can be queried on Free Edition is unproven. A failure decides whether the queries or the point-and-click recipe (User Story 3) is the primary path.

**Independent Test**: After one full run of the demo, run the smoke test and read the result in `specs/018-uc-lineage-walkthrough/gates.md`.

**Acceptance Scenarios**:

1. **Given** a completed demo run, **When** the smoke test asks about `gold_daily_sales`, **Then** it passes if at least one upstream table and at least one downstream table or view are returned, and `gates.md` records for each edge its direction and edge type (source kind, target kind, writer kind).
2. **Given** that result, **When** it is recorded, **Then** `gates.md` also says separately whether any dashboard appears as a reader; its absence does not fail the test.
3. **Given** the lineage record cannot be queried (not offered, or no permission can be obtained), **When** the result is recorded, **Then** `gates.md` names the failure and the point-and-click recipe becomes the committed path; the smoke test then passes only with a real screenshot of the catalog browser showing the same two edges (one upstream, one downstream).
4. **Given** no workspace is available, **When** the task is closed, **Then** it is ticked `[X] NOT RUN` with a pointer to the Unverified section of `gates.md`.

---

### User Story 2 - Trace the chain with three ready-made queries (Priority: P1)

The engineer opens one committed walkthrough and runs three queries: (a) everything downstream of the stream table `bronze_sales_stream`; (b) everything upstream of `gold_daily_sales`, with what wrote each step; (c) change impact of `dim_product`: everything downstream of it and everything that reads any of those. Each result is followed by a short text saying what should be there, what may be missing and why.

**Why this priority**: This is the lesson the feature teaches.

**Independent Test**: A person who did not build the demo runs the three queries and states, for each, which objects are affected and which known consumers the result does not show.

**Acceptance Scenarios**:

1. **Given** a completed demo run, **When** query (b) runs, **Then** it returns `silver_sales`, `bronze_sales`, `dim_store` and `dim_product`, each with the kind and identifier of the process that wrote the step, where the platform recorded one.
2. **Given** a completed demo run, **When** query (c) runs, **Then** it returns at least `gold_daily_sales`, `gold_promo_lift` and `gold_store_b2b_monthly`, each once, with the number of steps from `dim_product`.
3. **Given** the platform recorded a dashboard or other consumer that read an object of the trace without writing anything, **When** query (c) runs, **Then** that consumer is listed with its kind.
4. **Given** the workspace stream ingest and its reconciliation views exist, **When** query (a) runs, **Then** the objects it returns are among the four reconciliation views (see "Expected traces").
5. **Given** the stream table or its views do not exist, **When** query (a) runs, **Then** it returns no rows without failing, and the text beside it says which preconditions are missing.
6. **Given** the same object was written by many runs, **When** any query runs, **Then** each step appears once, with the time it was last recorded.

---

### User Story 3 - Finish the exercise without querying the lineage record (Priority: P2)

An engineer who has no permission to query the lineage record follows a committed recipe that answers the same three questions by clicking through the catalog browser's lineage view.

**Why this priority**: It keeps the tutorial runnable, but it is manual and not repeatable.

**Independent Test**: Follow only the recipe and reach the same three answers, or see each difference explained.

**Acceptance Scenarios**:

1. **Given** the recipe, **When** the engineer follows it, **Then** it has one numbered section per question, naming the object to open, the direction to expand and what to expect.
2. **Given** screenshots cannot be taken without a workspace, **When** the recipe is committed, **Then** each missing screenshot is marked as pending in words and listed as NOT RUN in `gates.md`; no drawn, edited or borrowed image stands in for one.
3. **Given** an object the engineer is not allowed to see, **When** they reach it in the browser, **Then** the recipe explains that it may show as hidden and who can see it.

---

### User Story 4 - Know where lineage stops (Priority: P1)

A reader of the README learns that lineage does not reach the message broker: any recorded chain begins no earlier than `bronze_sales_stream`, and the step "topic `retail.sales.line.v1` feeds `bronze_sales_stream`" is written down by hand next to the event contract. The same section compares it with the batch path, where files are pushed in from outside and any recorded chain begins at the ingest of those files, not at the source system.

**Why this priority**: A reader who believes lineage covers the broker or Odoo will underestimate the impact of a change.

**Independent Test**: Ask a reader of the README section "Reading lineage" what a change to the event schema would affect and how they know.

**Acceptance Scenarios**:

1. **Given** the README section, **When** the reader looks for the Kafka boundary, **Then** it is named, and a link leads to the contract document that records the manual step.
2. **Given** the contract document, **When** the reader opens it, **Then** it names the topic, the table it feeds, the program that does the feeding, the schema files and the views that depend on that table, and says the step is maintained by hand.
3. **Given** the README section, **When** the reader reads "What lineage covers and doesn't", **Then** dashboards, Genie spaces and models are described as not guaranteed, and no statement says they are recorded.
4. **Given** the README section, **When** the reader looks for the stream's effect on `gold_daily_sales`, **Then** it says there is none: the gold tables are fed by the batch files only.

---

### Expected traces (from the current definitions, not from a run)

| Question | Expected in the result | Conditions and doubts |
| --- | --- | --- |
| (a) downstream of `bronze_sales_stream` | `v_sales_comparison_all`, `v_sales_stream_status`, then `v_sales_batch_vs_stream` and `v_stream_reconciliation_health` | All four are views; no table is derived from the stream. They exist only in a workspace that runs the stream ingest and the on-demand reconciliation step. Whether creating a view is recorded is unverified. |
| (b) upstream of `gold_daily_sales` | `silver_sales`, `bronze_sales`, `dim_store`, `dim_product` | Behind `bronze_sales`, `dim_store` and `dim_product` are uploaded files, not tables. |
| (c) downstream of `dim_product`, pipeline tables | `gold_daily_sales`, `gold_promo_lift`, `gold_store_b2b_monthly` (through `gold_daily_sales`) | Required (SC-003). |
| (c) other objects | `sales_metrics`, `gold_stock_cover`, `dim_product_catalog`, `dim_product_embedding`, the search index `dim_product_catalog_index` | Views may not be recorded, and whether the index is recorded at all is unknown; the last three exist only after the catalog-search steps are run by hand. |
| (c) real dependencies expected to be **absent** | the forecast outputs (`gold_demand_forecast` and its history, `forecast_accuracy`, `gold_b2b_known_units`, `gold_b2b_quality`), `pos_forecast_features`, `gold_forecast_approved`, the registered models, and, through the forecast, part of `gold_stock_cover` | These steps move the data through in-memory processing that the lineage record is not expected to follow. |

### Edge Cases

- The demo has not run, or lineage has not arrived yet (it is not immediate): an empty result is explained as "not recorded", never as "nothing depends on this".
- A dashboard or Genie space appears only after someone has used it, if at all.
- The record keeps history for about a year: an object that was renamed, dropped or no longer read may still appear, so every step carries the last time it was seen.
- A table that is rewritten from itself, or two objects that read each other, must not make a trace loop or repeat rows.
- Steps that have a file location instead of a table name, or a reader with no written object, must not be silently lost where the question needs them.
- Tables of the same name in another catalog or schema are not mixed into a trace.
- Retail groups missing (the usual case in open access mode, which has no regional access control): the on-demand reconciliation step grants to `retail-hq` first and to the six region groups later, in both modes. Without `retail-hq` it is expected to stop before creating any view, and (a) is then empty; with `retail-hq` but not all region groups it is expected to stop part-way, without creating `v_sales_stream_status`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The smoke test of User Story 1 MUST be the first task. A failed run MUST make the recipe of User Story 3 the committed path; a NOT RUN deferral does not stop the other work.
- **FR-002**: One committed walkthrough MUST hold exactly three queries answering questions (a), (b) and (c), each with text saying what to expect and what may be missing. The text of (c), and section (c) of the recipe, MUST also say how to read forward from `gold_daily_sales`: what is built from it and which recorded readers read it.
- **FR-003**: The queries MUST read only the lineage record's source name, source file location, target name, source kind, target kind, writer or reader kind, writer or reader identifier (where present) and event time. The file location names a step that has no table name; the target kind tells a reader apart from a write and names what kind of object was written.
- **FR-004**: Traces (a) and (b) and the object list of (c) MUST follow the chain to any depth, end when there is nothing new, list each object once with its distance from the starting object (the fewest recorded steps, which may be fewer than the steps in the code, because a read through a view can also be recorded as a direct step), and terminate on cycles.
- **FR-005**: Query (b) MUST show what wrote each step using the writer kind and identifier. The kind of the source object MUST NOT be presented as the writer.
- **FR-006**: Query (c) MUST also list recorded readers that wrote nothing (for example a dashboard), without presenting them as derived tables.
- **FR-007**: No query MAY fail because an object of the trace is absent; an empty result is a valid outcome.
- **FR-008**: The queries MUST only read the lineage record. The walkthrough MUST NOT create, change or grant anything, and MUST NOT read business data, event payloads or secrets.
- **FR-009**: The walkthrough MUST state which permission is needed to query the lineage record and who grants it, MUST say that this permission exposes lineage beyond this demo, and MUST NOT grant it from any project job.
- **FR-010**: The recipe of User Story 3 MUST answer the same three questions through the catalog browser and MUST contain only real screenshots; missing ones are marked pending. It MUST link to the contract document that records the manual Kafka step.
- **FR-011**: The README MUST gain a section "Reading lineage" with: how to run the walkthrough and the recipe, the paragraph "What lineage covers and doesn't", the Kafka boundary with a link to the contract document, and one paragraph comparing the streaming step with the batch extract step.
- **FR-012**: A contract document for `retail.sales.line.v1` MUST be created beside the existing schema files, recording the manual step topic → `bronze_sales_stream`. The schema files MUST NOT change.
- **FR-013**: The README or walkthrough MUST list the dependencies the record is expected to miss (see "Expected traces"), so that change impact is never judged from the query alone.
- **FR-014**: No text MAY claim that dashboards, Genie spaces or models appear in lineage until a run has shown it, or that regional access control exists on Free Edition. No text MAY suggest that the queries can tell a Genie space read apart from another read.
- **FR-015**: The feature MUST work in both access modes without changing existing tables, grants, jobs or pipelines, and MUST say where the two modes differ in what a walker can see or create.
- **FR-016**: The trace logic (depth, one row per step, cycles, readers, empty result) MUST be testable without a workspace against made-up lineage records (including a shortcut step through a view), and a local check MUST fail when the expected lists stop matching the project's SQL definitions, or when a code file not yet classified names a traced object. The check does not detect a new object written by an already classified Python file, or a consumer outside the code folders (a Genie space, something made in the workspace UI).
- **FR-017**: Every workspace step that was not run MUST be listed in an Unverified section of `gates.md`, and its task ticked `[X] NOT RUN` with a pointer to it. No step or example MAY use the `DEFAULT` profile.

### Key Entities

- **Lineage step**: a source object (or file location), a target object (or none), the source's kind, the kind and identifier of what ran, and when it was recorded.
- **Trace**: the steps reachable from one starting object in one direction, each with its distance.
- **Consumer**: something recorded as reading an object without writing one.
- **Manual step**: a dependency the platform does not record, written down by hand (topic → stream table).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The smoke test passes (by the query, or by the real screenshot of User Story 1 scenario 3), or `gates.md` records the failure and the recipe becomes the committed path, or it records NOT RUN.

SC-002 to SC-004 are measured in a workspace; each one not measured is listed as Unverified, not as met.

- **SC-002**: A new engineer with the demo already run and the permission already granted runs the three queries and reads the results in under 15 minutes.
- **SC-003**: Query (c) returns all three pipeline tables downstream of `dim_product`, with no duplicate and no object that does not derive from it.
- **SC-004**: Query (b) returns all four upstream tables of `gold_daily_sales`.

Measured without a workspace:

- **SC-005**: A reader of the README section answers correctly that lineage does not cover the broker, that the stream does not feed the gold tables and that the forecast outputs need a manual check.
- **SC-006**: The local tests of FR-016 pass, and every unrun step is listed in `gates.md`.

## Findings against the F17 entry

Checked against the code and the official documentation on 2026-12-23. Technical evidence is in `research.md`.

| Claim in the entry | Finding | How this spec treats it |
| --- | --- | --- |
| The stream is a new upstream of the bronze → silver → gold → dashboard chain | Does not hold: it is a side branch read only by the reconciliation step | Stated in User Story 4 |
| At least 4 downstream tables of the stream table | Does not hold as written: at most 4 objects, all views, under preconditions | Expected, not a pass criterion |
| At least 3 upstream tables of `gold_daily_sales` | Holds: 4 | SC-004 |
| Three queries need only the columns the entry lists | Does not hold: a step from a file has no name, and a reader cannot be told from a write | FR-003 adds the source file location and the target kind |
| The writing job is named through the source kind | Does not hold: that field describes the source object | FR-005 |
| The writer or reader kind may be a model | Not supported: the documented values include no model | No model claim (FR-014) |
| ML artefacts read `gold_daily_sales` | Does not hold: the forecast and serving inputs are built from `silver_sales` | Not expected |
| Tracing reaches every dashboard widget | Does not hold: the record identifies a dashboard, not a widget | Dashboard level only |
| The lineage query inherits the walker's ordinary access | Does not hold: an administrator must grant access to the record | FR-009 |
| Kafka is never recorded | Not automatic; the documentation describes registering external assets by hand, which is out of scope | "Not recorded automatically" |
| The contract document exists to be extended | Does not hold: only the schema files exist | FR-012 creates it |
| Trace `gold_daily_sales` forward to every consumer | No query starts there: `gold_daily_sales` is one step below `dim_product`, so query (c) covers what is derived from it and who read it, as far as recorded | FR-002: text beside (c) and recipe section (c) |
| Downstream table closure of `dim_product` | Incomplete by nature: forecast and feature outputs are not expected to be recorded | FR-013, SC-003 |

## Assumptions

- The walker is the person who deployed the demo (owner of its objects). Other users may see hidden objects in the browser: `bronze_sales` and `silver_sales` are granted to no reader group in either access mode (`dim_store`, `dim_product` and `gold_daily_sales` are granted to readers).
- "At least one full run" means the daily job has completed. The dashboard is opened once before looking for it as a consumer.
- Trace (a) stays as the entry asks even though it may be empty on Free Edition; the README says so. The reconciliation step is not changed to suit open mode.
- The AI-on-CRM-notes objects (F16) are not part of any of the three traces: none reads `dim_product`, `gold_daily_sales` or the stream table.
- A Genie space is created by hand and may not exist; nothing requires it.
- No local substitute exists for the lineage record: the local stream table is outside the catalog and leaves no lineage.
- **Out of scope**: column-level lineage, registering external lineage for Kafka or Odoo, making the forecast steps emit lineage, automated impact alerts, changes to existing pipelines, jobs or grants.
- **Dependencies**: F11 (topic and contract), F12 (stream ingest), F7 and F7b (access modes), F8 (dashboard).

## Risks

- **Lineage record not available or not grantable on Free Edition**: the documentation says nothing either way. Mitigation: User Story 1 first, then the recipe.
- **The browser view may also be unavailable**: then nothing can be shown, which `gates.md` records; the README and contract document still ship.
- **Over-trusting the result**: an engineer reads a short trace as full impact. Mitigation: FR-013 and SC-005.
- **Drift**: a later table changes the expected lists. Mitigation: FR-016, within the limit it states.

## Open Questions

- None. Decided at planning: the walkthrough does not show which Genie space read a table (FR-003, FR-014).
