# Feature Specification: AI on CRM Notes (opportunity sentiment and weekly at-risk digest)

**Feature Branch**: `feature/F16-ai-functions-crm-notes`

**Created**: 2026-12-23

**Status**: Completed (2026-12-23), workspace gates pending

**Input**: User description: "F16. AI Functions on CRM notes — sentiment + weekly digest in dashboard" (full text: `docs/plan.md`, section F16, and its Free Edition smoke test in the same file).

## Clarifications

### Session 2026-12-23

The first two answers were chosen by the pipeline coordinator because no answer came from the user side, and the last two are defaults taken during this stage. A person may revisit any of them.

- Q: Which text is sentiment derived from, given that opportunities have no description today? → A: Opportunities get a description. This feature adds it to the CRM collection, the data flow and the sample data, with written sample texts. Sentiment is not derived from the opportunity name or the lost reason.
- Q: Must the settings pin be truly controlled, or only declared by hand? → A: Truly controlled: a fixed model, randomness fixed at zero and our own instruction texts, all of which actually determine each AI call. A hand-declared label is not acceptable. So the platform's general model call is used, not its ready-made classify and summarise capabilities, which `docs/plan.md` names. The zero-calls-on-second-run and test stand-in criteria apply to whatever model call is used.
- Q: How are the five at-risk rows ordered, and what does a region see when a customer has several regions and company-wide totals? → A: The order of FR-009. A region's digest covers the at-risk customers whose regions include it, ranked and described by their company-wide totals, as F10 already shows them.
- Q: What does the per-opportunity sentiment widget show, since the dashboard has none today? → A: A table with one row per visible opportunity, as defined in FR-025.

### Amendment 2026-12-23: open access mode (F7b)

F7b was merged after this specification was written. FR-029, SC-007, US2 scenario 6, three edge cases and the dependency
on F7b were added, and the one-region criteria were limited to enforced mode. Design: research R11.

## User Scenarios & Testing *(mandatory)*

The users are a sales manager, who reads the existing sales dashboard, and an onboarding engineer, who builds and runs the feature to learn how AI can be applied to data already in the demo.

### User Story 1 - Know whether the platform can do it (Priority: P1)

Before any feature code, the engineer checks on scratch data that the platform's general model call, with a chosen model, randomness and instructions, can be used within the free account's quota: one text is classified and three rows are summarised.

**Why this priority**: Availability and quota on the free account are unproven. The result decides whether the workspace steps can run at all.

**Independent Test**: Run the check and read its record in the feature's gates log.

**Acceptance Scenarios**:

1. **Given** a live workspace chosen by the engineer, **When** one classification and one summary of three rows are requested, **Then** both succeed and the number of calls and any quota information are recorded.
2. **Given** either request fails, **When** the result is recorded, **Then** the failure is named and no document claims that the widgets show real AI output.
3. **Given** no workspace is available, **When** the task is closed, **Then** it is recorded NOT RUN, and local work continues.

---

### User Story 2 - See how each opportunity reads (Priority: P1)

A sales manager opens the dashboard and sees a list of opportunities, each with a sentiment label (positive, neutral or negative) derived from the opportunity's description.

**Why this priority**: It is the most visible result of the feature and needs nothing but the opportunities.

**Independent Test**: Run the label step on the demo opportunities, open the dashboard and compare a few labels with the descriptions.

**Acceptance Scenarios**:

1. **Given** labels have been produced, **When** the manager opens the dashboard, **Then** every opportunity the manager may see appears with exactly one of positive, neutral, negative or "no label".
2. **Given** an opportunity has no description, **When** the label step runs, **Then** no AI call is made for it and it shows "no label".
3. **Given** unchanged data and settings, **When** the label step runs a second time, **Then** it makes zero AI calls and every label is the same.
4. **Given** one description changes, **When** the next run completes, **Then** only that opportunity is classified again and the label of its old text is no longer shown.
5. **Given** an enforced deployment and a manager limited to one region, **When** the manager views the list, **Then** only opportunities that the access rules already allow are shown.
6. **Given** a deployment in open access mode (F7b), **When** any workspace user views the list, **Then** every opportunity is shown, and no document claims that it is limited by region.

---

### User Story 3 - Read the weekly at-risk digest (Priority: P1)

A sales manager sees a short text that summarises the five most at-risk customers of each region the manager can see, based on the customer health score (F10).

**Why this priority**: It turns the health score into something a manager can read in a few seconds, and it teaches summarisation over several rows.

**Independent Test**: Run the digest step, open the dashboard as a manager of one region, and check the text against that region's at-risk rows.

**Acceptance Scenarios**:

1. **Given** a region with at-risk customers, **When** the digest step runs, **Then** a digest for the current week covers at most five of them, chosen by the ranking of FR-009.
2. **Given** a region with no at-risk customer, **When** the digest step runs, **Then** no AI call is made for it and the widget says there is nothing at risk (FR-028).
3. **Given** unchanged data and settings within the same week, **When** the step runs again, **Then** it makes zero AI calls and the text is identical.
4. **Given** the rows behind a region's digest change, **When** the next run completes, **Then** that region's digest is produced again and the other regions' are not.
5. **Given** an enforced deployment and a manager limited to one region, **When** the manager opens the dashboard, **Then** no digest of another region is visible, neither its text nor the fact that it names a customer.

---

### User Story 4 - Change the AI settings safely (Priority: P2)

An engineer changes the settings that determine the AI output, and all stored results are replaced by results made with the new settings.

**Why this priority**: Stored results are only trustworthy if a change of settings cannot leave old output on screen. It matters after the widgets exist.

**Independent Test**: Store results, change one setting, run again and inspect what is stored and what is shown.

**Acceptance Scenarios**:

1. **Given** stored results, **When** the settings identifier changes (model, whose name carries its version, a model parameter or an instruction text) and the next run completes, **Then** every result has been produced again and none made with the old settings remains stored.
2. **Given** the settings changed but the old results have not been removed yet (or the removal step was skipped or failed), **When** the dashboard is viewed, **Then** no result made with old settings is shown.
3. **Given** a run is interrupted after removing old results, **When** it runs again, **Then** it produces the missing results without duplicating any.

---

### User Story 5 - Verify the behavior without a workspace (Priority: P2)

A developer runs the tests locally and in continuous integration with the AI capabilities replaced by stand-ins that answer from prepared examples.

**Why this priority**: The automated checks must stay free, offline and repeatable.

**Independent Test**: Run the test suite with no network and no account.

**Acceptance Scenarios**:

1. **Given** no network, **When** the tests run, **Then** they pass using prepared answers.
2. **Given** a generation request that carries no settings identifier, **When** it reaches a stand-in, **Then** the test fails.
3. **Given** two consecutive runs over unchanged data, **When** the calls are counted, **Then** the second run counts zero.

---

### Edge Cases

- A description is empty or only spaces, or contains only formatting with no words: treated as no description.
- A description is very long, or in Spanish: it is still labelled, or recorded as failed; it never stops the other rows.
- The AI capability returns an error, nothing, or a label outside the three: nothing is stored for that item, it shows "no label" or no digest, the failure is visible in the run's record, and the next run tries it again.
- The quota runs out part way: results already stored are kept and shown, and the next run continues from there.
- A new week starts with unchanged data: the digest is produced once for the new week; earlier weeks are not shown.
- An opportunity is deleted or an archived one returns: the list follows the current opportunities.
- An opportunity has no store, so no region: it is visible only to those the existing access rules already let see such rows.
- An opportunity moves to another region with the same text: only the new region sees it; no new AI call is needed.
- A customer has opportunities in several regions: it may appear in each of those digests, with its company-wide figures, as F10 already shows them.
- A region has fewer than five at-risk customers: the digest covers those that exist.
- The producing step runs as an identity that cannot see all regions: it stops without removing or producing anything. In open access mode every identity sees all regions, so it does not stop.
- A workspace with no account groups (open access mode): the job finishes, the producing step runs and both widgets show every region to every user.
- A deployment switches from open to enforced: the stored results stay and follow the enforced rules again; grants made in open mode stay until revoked by hand, as for F7b.
- The producing step has never run: the dashboard still opens, existing widgets work and the new ones show no AI output: every opportunity reads "no label" and each region reads "not available" or "nothing at risk".

## Requirements *(mandatory)*

### Functional Requirements

**Availability**

- **FR-001**: The check of User Story 1 MUST be the first task, and its result (passed, failed or NOT RUN) MUST be recorded.

**Opportunity description**

- **FR-026**: Opportunities MUST gain a free-text description that is collected from the CRM and carried through the data flow. A CRM without descriptions MUST still be collected.
- **FR-027**: The sample data, both the committed CRM extract and the script that fills the demo CRM, MUST carry written descriptions covering positive, neutral and negative tones, with some opportunities left without one. The texts hold no personal data, and the rest of the sample data MUST stay unchanged.

**Sentiment**

- **FR-002**: Each opportunity MUST receive a sentiment label of positive, neutral or negative, derived from its description only, never from its name or lost reason.
- **FR-003**: Opportunities without source text MUST NOT cause an AI call and MUST be shown as "no label", not as neutral.
- **FR-004**: Each label MUST be stored and identified by the opportunity, a fingerprint of the text it was made from, and the settings identifier. A stored label MUST be reused while all three are unchanged.
- **FR-005**: The list shown to users MUST combine current opportunities with the stored label that matches both the current text and the current settings; anything else is shown as "no label".

**Weekly digest**

- **FR-006**: For each region, the digest MUST summarise at most five at-risk customers, where "at risk" is the lowest health level of F10. A region's candidates are the at-risk customers whose regions include it; a customer with no region is in no digest.
- **FR-007**: Each digest MUST be stored and identified by the calendar week of the run, the region, a fingerprint of the rows summarised, and the settings identifier. A stored digest MUST be reused while all four are unchanged.
- **FR-008**: The dashboard MUST show, per visible region, only the digest of the current calendar week that matches the current settings and the current at-risk rows, with the week and the customers it covers. When none matches, it MUST NOT show an outdated text or a digest of an earlier week.
- **FR-009**: The five customers MUST be chosen by a fixed, repeatable order: fewest health points, then largest open pipeline value, then customer identifier. All figures are the company-wide totals of F10, not amounts of the region, and the widget MUST say so. Only the customer name, health points, open pipeline value, recent won value, win rate trend and days since the last win go into the summary and its fingerprint.
- **FR-028**: For each visible region the widget MUST show exactly one of: the digest; "nothing at risk" when the region has no at-risk customer now (no stored result or AI call needed); or "not available" when it has at-risk customers and no matching digest, whether not yet produced, failed or outdated.

**Settings pin**

- **FR-010**: Every AI call MUST be determined by a fixed model chosen by the project, a randomness setting fixed at zero and the project's own instruction texts. The model's version is the one in its name; no separate version value is read or declared. Other model parameters that are set, such as the output limit, are part of the settings. A single settings identifier MUST stand for those values and MUST be derived from the ones actually used in the calls, never declared by hand. A capability that does not let the caller set all three MUST NOT be used.
- **FR-011**: When the identifier changes, each producing run MUST first remove every stored result made with another identifier and then produce the missing ones. Stored results hold the current identifier only; no in-store history of earlier settings is kept, and the project's version history is the record.
- **FR-012**: Independently of FR-011, nothing made with another identifier MUST ever be shown.

**Producing and scheduling**

- **FR-013**: A scheduled step, part of the project's daily run and runnable on its own, MUST produce the missing labels and digests after the opportunities and health scores are refreshed. It ships paused like the rest of the schedule.
- **FR-014**: Displaying or refreshing the dashboard MUST NOT cause any AI call; only the producing step calls AI.
- **FR-015**: Each run MUST record how many classification and summary calls it made, how many results it reused, how many it removed and how many failed, so that "zero calls" can be checked from the run record.
- **FR-016**: A failure of one item MUST NOT stop the others, and running the step again MUST NOT create duplicates. A failure of this step MUST NOT block the refresh of the rest of the demo.
- **FR-017**: The step MUST stop before removing or producing anything if it cannot see all regions.

**Dashboard**

- **FR-018**: The existing dashboard MUST gain two widgets, the labelled opportunity list and the weekly digest. Existing widgets MUST be unchanged, and the documented copy of the dashboard's queries MUST include the two new ones.

- **FR-025**: The sentiment widget MUST be a table with one row per opportunity the viewer may see: opportunity name, customer name, region, stage, status and sentiment label (or "no label"), newest opened first, ties broken by opportunity identifier.

**Access and privacy**

- **FR-019**: Every stored or displayed row holding per-region data MUST carry its region and be restricted by the existing region access rules (F7), including the stored results themselves. In open access mode (F7b) the same regions and filters are kept but the rules allow every row, so nothing is restricted. The region that decides who sees a result MUST be the opportunity's current one, also when a stored label is reused. A new item MUST be unreadable until access is granted explicitly.
- **FR-020**: The widgets MUST NOT expose personal data beyond what the existing masking already allows: the raw description is not shown, and the digest is built only from health figures and company names, never contact emails.
- **FR-021**: The feature MUST NOT introduce any new secret. The settings identifier is non-sensitive and may be shown.
- **FR-029**: The feature MUST work in both access modes of F7b, `enforced` (default) and `open`, with the same stored data, views and filters. Only the readers of the granted objects differ: in `open` mode every object F16 grants goes to all workspace users, and the stored results stay granted to no one. Behaviour in `enforced` mode MUST be the same as without this requirement. No document may claim regional access control for `open` mode, and the README MUST say that in it every user sees every opportunity label and every region's digest.

**Testing and documentation**

- **FR-022**: Local and continuous-integration tests MUST replace the model call, whatever call is used, with stand-ins that answer from prepared examples, MUST fail on a request with no settings identifier, and MUST count calls.
- **FR-023**: The project README MUST describe how to run the step, how to change the settings, what it costs in calls and what remains unverified.
- **FR-024**: Every workspace step not run MUST be listed as unverified in the feature's gates log and never claimed as done.

### Key Entities

- **Opportunity**: an existing CRM opportunity with its region and its description (new), the text its sentiment comes from.
- **Stored sentiment**: opportunity, text fingerprint, settings identifier, label, region.
- **Customer health row**: the existing F10 result per company: health level, points, figures and regions.
- **Stored digest**: week, region, fingerprint of the rows summarised, settings identifier, text, customers covered.
- **Settings identifier**: the single value derived from the model name (which carries its version), the model parameters including randomness, and the instruction texts.
- **Run record**: counts of calls, reused, removed and failed items.

## Success Criteria *(mandatory)*

### Measurable Outcomes

SC-002 and SC-003 hold for whatever model call is used. SC-001 and SC-002 are measured in a workspace; if not measured they are listed as unverified, not as met.

- **SC-001**: Both new widgets show real AI output in the workspace dashboard, and 100% of displayed labels and digests are identical across three refreshes with unchanged data.
- **SC-002**: A second scheduled run in the same week over unchanged data makes 0 AI calls, according to the run record of the workspace job.
- **SC-003**: In local tests, the second run over unchanged data makes 0 calls to the stand-ins, and all tests pass with no network.
- **SC-004**: After any change to the settings identifier, 100% of shown results come from the new settings after one run, and 0 stored results carry the old identifier.
- **SC-005**: On an enforced deployment, a test user limited to one region sees 0 opportunities or digests of other regions. It does not apply to open access mode.
- **SC-007**: On a workspace with no account groups, deployed in open access mode, the job finishes with the F16 steps successful.
- **SC-006**: Changing one opportunity's text leads to exactly 1 new classification call in the next run when the new text has no stored label, and none otherwise.

## Assumptions

- "Each opportunity" means opportunities only, not leads, including open, won, lost and archived ones.
- "Week" is the calendar week (ISO numbering) in which the producing step runs; the zero-call criterion applies within one week, since a new week produces one new digest per region with at-risk customers.
- "Top five at-risk" follows FR-009; the entry names no order.
- The digest is stored per region, so a chain-wide viewer sees one per region and not a single chain digest.
- The entry names ready-made classify and summarise capabilities and mentions free-form generation. The requirements use the general model call for classification and summarising only (FR-010).
- Sample descriptions are written in English, like the stages and lost reasons of the demo CRM. A demo CRM already filled before this feature gets descriptions only if it is recreated. A workspace that already ingested the committed sample gets them only after a full refresh of the raw opportunity table, because the edited file keeps its name and is not read again.
- Stored results are maintained by the producing step, which can remove and add rows; they are not derived tables that are rebuilt on every refresh.
- Digests of earlier weeks may remain stored under the current settings; they are never shown (FR-008).
- **Out of scope**: alerts or messages with the digest, editing or correcting labels, history of settings, evaluation of label accuracy, translation, changes to the health score.
- **Dependencies**: F7 (access rules; its enforcement is not yet verified in a workspace), F7b (open access mode; merged, not verified in a workspace), F8 (dashboard as code), F10 (health score). The dashboard is the existing one.
- The free account cannot have the region groups (F7 gate G1 failed on 2026-12-22), and it is the only workspace available, so F16 can only run there in open access mode. The one-region check (SC-005) and everything else specific to enforced mode stay NOT RUN.

## Risks

- **Quota or availability**: the AI capabilities may be unavailable or capped on the free account. Mitigation: User Story 1 first; stored results mean each item is paid for once.
- **Model changes under the same name**: the platform could change the model behind the chosen name, which already carries its version, without the identifier changing; it cannot be detected. Stored results stay stable, but new ones may differ.
- **Sample text**: with synthetic descriptions, labels demonstrate the mechanism, not business insight.
- **Over-trust**: a generated summary can misstate figures; the widget shows the covered customers so it can be checked.
