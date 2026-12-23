# Feature Specification: Customer Health Score Written Back to Odoo

**Feature Branch**: `feature/F9-F10-planner-app-and-health-writeback`

**Created**: 2026-12-21

**Status**: Completed (2026-12-22), workspace gates pending

**Input**: User description: "F10. Customer health score written back to Odoo. Insight flows only one way, from Odoo into Databricks; sales teams work in Odoo and would benefit from seeing a lakehouse-computed signal there. As a B2B salesperson, I want each customer's health score visible in Odoo, so that I can prioritize accounts at risk without opening another tool. Scope: a score per business customer in a new gold table (won value in the last 90 days, open pipeline, win rate trend, days since the last won deal), starting with a transparent rule-based score, a model being out of scope; a write-back job using the JSON-2 API that updates a contact tag (`Health: high`, `medium`, `low`) on each company, using standard Odoo fields so no custom module is needed; only changed scores are written, and each run logs updated, unchanged and failed records. Acceptance: after the job runs, every company with opportunities has exactly one health tag in Odoo, matching the gold table; a second run with no data changes makes no write calls; the write-back uses a dedicated Odoo user and API key with only the rights it needs. Touches: new `odoo/odoo_writeback.py`, `src/pipeline/crm_pipeline.sql` (score table), `databricks.yml` (job task), README. Security: writes go to a production-like system, so add a `--dry-run` flag and test against a separate Odoo database first."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A health score per business customer (Priority: P1)

An analyst or sales lead reads one table in the lakehouse with, for every company that has opportunities, its health level (high, medium or low) and the four figures that produced it.

**Why this priority**: The score is the insight. It can be checked and agreed with the sales team before anything is written to Odoo.

**Independent Test**: Refresh the data and recompute a few companies' figures and levels by hand from their opportunities, using the published rule.

**Acceptance Scenarios**:

1. **Given** a company with opportunities, **When** the data is refreshed, **Then** it appears exactly once with its four figures, its points and its level.
2. **Given** a company with no opportunities, **When** the data is refreshed, **Then** it has no score.
3. **Given** unchanged source data, **When** the data is refreshed on a later day, **Then** every figure and level is the same.
4. **Given** a user limited to some regions, **When** they read the scores, **Then** they see only companies with opportunities in those regions.

---

### User Story 2 - The salesperson sees the health level in Odoo (Priority: P1)

After a write-back run, a salesperson opens a company in Odoo, or filters the contact list by tag, and sees one health tag, so they can work on the low ones first.

**Why this priority**: It is the outcome the feature exists for.

**Independent Test**: Run the write-back against a test Odoo database and compare each company's health tag with the score table.

**Acceptance Scenarios**:

1. **Given** companies without health tags, **When** the write-back runs, **Then** every scored company has exactly one health tag matching its level.
2. **Given** a company whose level changed, **When** the write-back runs, **Then** the old health tag is replaced by the new one and its other tags are untouched.
3. **Given** a second run with no data changes, **When** it finishes, **Then** it has made no changes in Odoo and reports every company as unchanged.
4. **Given** a company that someone gave two health tags, or a wrong one, by hand, **When** the write-back runs, **Then** it ends with exactly the one tag matching the score table.
5. **Given** a company with a health tag that no longer has a score (its opportunities were deleted), **When** the write-back runs, **Then** its health tag is removed.
6. **Given** health tags written to Odoo, **When** the data is next extracted and refreshed, **Then** no company's industry has changed because of them.

---

### User Story 3 - The operator writes safely (Priority: P2)

The person who operates the write-back previews what would change, tries it on a separate Odoo database, and then runs it against the real one with an account that can do little else.

**Why this priority**: Writing to a production-like system needs a way to check before and to limit damage; the outcome of story 2 should not be switched on without it.

**Independent Test**: Preview against a test database and confirm nothing changed; then check that the dedicated account is refused actions outside its purpose.

**Acceptance Scenarios**:

1. **Given** pending changes, **When** the operator runs a preview, **Then** every change that would be made is listed and Odoo is not modified.
2. **Given** one company whose update is rejected, **When** the write-back runs, **Then** the others are still processed, the failure is logged with the company and the cause, and the run ends as failed.
3. **Given** the dedicated write-back account, **When** it is used to change opportunities or to manage users (actions standard Odoo permissions can refuse independently of contact update), **Then** Odoo refuses.
4. **Given** missing or rejected credentials, **When** the write-back starts, **Then** it stops without changing anything and says why, without showing the key.

---

### Edge Cases

- The score table is empty or cannot be read: the run stops and changes nothing, so that existing health tags are not all removed.
- A company exists in the score table but no longer in Odoo: it is logged as failed or skipped with the reason, and the run continues.
- An opportunity is linked to an individual contact and not to a company: it does not score any company.
- A company has only open opportunities (never won): it is scored by the same rule.
- One of the two win rate periods has no decided opportunities: the trend is shown as unknown and earns no point.
- Lost opportunities are archived in Odoo: they still count in the win rate.
- The connection fails in the middle of a run: a later run completes the remaining changes without duplicating any.
- A health tag does not exist in Odoo yet: the run does not create a second tag with the same name on later runs.

## Requirements *(mandatory)*

### Functional Requirements

**Score**

- **FR-001**: The system MUST keep a gold table with exactly one row per company that has at least one opportunity (open, won or lost).
- **FR-002**: Each row MUST show: won value in the last 90 days, open pipeline value, win rate trend (win rate of the last 180 days, of the 180 days before, and the direction), days since the last won deal, the points and the level. The four figures are summed across ALL the company's opportunities, including those outside the viewer's regions; a regional viewer sees the same figures and level that `retail-hq` sees for any company they can see at all. The score is a company-wide signal, not a regional one; the region filter decides visibility, not the numbers.
- **FR-003**: Values MUST be the expected monthly contract values of the CRM and MUST NOT be added to retail revenue.
- **FR-004**: The level MUST follow a published rule, one point for each of: (a) won value in the last 90 days above zero; (b) open pipeline above zero; (c) recent win rate equal to or above the previous one, both known AND at least one of the two above 0% (a 0% vs 0% comparison earns no point, so a company that has only ever lost is not rewarded for being stable at the bottom); (d) last won deal 180 days ago or less. 3 or 4 points = `high`, 2 = `medium`, 0 or 1 = `low`. `low` means the account is at risk.
- **FR-005**: The periods and limits of FR-004 MUST be defined in one place.
- **FR-006**: All periods MUST be measured from the date of the latest opening or closing among all opportunities, so that unchanged data gives unchanged scores.
- **FR-007**: Records deleted in Odoo MUST NOT count.
- **FR-008**: The table MUST follow the existing region-based access rules: each user sees only companies with opportunities in their regions, and it is not readable until access has been granted. A company whose opportunities span several regions MUST be visible to any user who sees any one of those regions; a company whose opportunities have no store (and therefore no region) MUST be visible to `retail-hq` only.
- **FR-008a**: The write-back MUST read the table through an identity that sees every row (a member of `retail-hq`). A region-limited identity MUST be refused, because reading only a filtered slice would then remove the tags of every company outside that slice (FR-012).

**Write-back**

- **FR-009**: After a successful run, every scored company MUST carry exactly one of the contact tags `Health: high`, `Health: medium`, `Health: low`, matching the table.
- **FR-010**: The write-back MUST change only health tags; all other tags and fields of the company MUST stay as they are.
- **FR-011**: The write-back MUST compare with the tags currently in Odoo and MUST write only for companies whose health tags differ. With nothing to change, it MUST make no write calls.
- **FR-012**: Companies that carry a health tag but have no score MUST have it removed. The removal applies only when the write-back has read the complete score table (FR-008a); a partial read MUST NOT remove tags from companies it did not see.
- **FR-013**: Health tags MUST NOT be read as a company's industry, and MUST NOT change any other existing figure.
- **FR-014**: Each run MUST log, per record, whether it was updated or failed (with the cause). Unchanged records are counted in the run totals (updated, unchanged, failed) but are NOT logged individually. It MUST end as failed when any record failed.
- **FR-015**: The write-back MUST offer a preview (`--dry-run`) that reports the intended changes and makes no write calls.
- **FR-016**: The write-back MUST stop without changes when the score table is empty or unreadable, when the running identity is not a member of `retail-hq` (completeness cannot be confirmed), or when the credentials are missing or rejected.
- **FR-017**: It MUST use only standard Odoo fields and MUST NOT require a custom module.

**Security and operation**

- **FR-018**: The write-back MUST use its own Odoo user and API key, separate from the extract and seed credentials, limited to reading and updating contacts and reading contact tags as far as standard Odoo permissions allow. The three health tags (`Health: high`, `Health: medium`, `Health: low`) MUST be created once by the setup, not by the write-back, so the dedicated account MUST NOT require tag-create rights. What that account can still do beyond changing health tags MUST be documented.
- **FR-019**: Keys MUST NOT be stored in the repository or appear in logs.
- **FR-020**: The documentation MUST describe the score rule, how to set up the dedicated account, how to test against a separate Odoo database, and how to run and schedule the write-back.

### Key Entities

- **Customer health score**: one per company with opportunities; the four figures, points, level, the reference date and the regions that may see it.
- **Health tag**: one of three Odoo contact tags; a company carries at most one of them.
- **Write-back run**: its mode (preview or live), target, and the updated, unchanged and failed records.
- **Write-back account**: the dedicated Odoo user and key.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After a run, 100% of companies with opportunities carry exactly one health tag, and 100% match the score table.
- **SC-002**: A second run with no data changes makes 0 write calls.
- **SC-003**: A preview run makes 0 changes in Odoo and lists the same companies that the following live run updates.
- **SC-004**: A salesperson can list their at-risk accounts inside Odoo with one tag filter, without another tool.
- **SC-005**: For any company, a reader can explain its level from the figures in its row and the published rule.
- **SC-006**: A run over the demo's 150 companies finishes in under 2 minutes.

## Assumptions

- The rule and its limits in FR-004 are a starting proposal chosen here; the request asked for a transparent rule without giving one. The sales team can change them.
- The write-back runs from a machine that can reach Odoo, as the extract does today, because Databricks Free Edition cannot connect to a private server. The request lists a job task in `databricks.yml`; planning CONFIRMS the write-back does NOT run as a Databricks job task — it runs from the same cron/Docker host that already runs `odoo_extract.py`. README documents the setup. The score table itself is refreshed by the existing daily pipeline.
- Scores are as fresh as the last extract and pipeline refresh.
- Only companies (not individual contacts) are scored, matching what the extract brings.
- Archived companies with opportunities are scored and tagged too.
- Tags are visible to every Odoo user who can see the contact; region-based access applies to the lakehouse, not to Odoo.
- A model-based score, score history, and alerts or activities in Odoo are out of scope.
