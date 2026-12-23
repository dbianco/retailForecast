# Feature Specification: Reliable Odoo Extractor

**Feature Branch**: `feature/F2-odoo-extractor-reliability`

**Created**: 2026-12-17

**Status**: Completed (2026-12-18)

**Input**: User description: "F2. Reliable Odoo extractor: retries, logging and unit tests. The Odoo client raises on the first error and the extract only prints to the console; the watermark is saved even when nothing was uploaded. A scheduled extract must survive temporary failures, leave a trace, and never lose CRM changes."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - No CRM change is lost when a run fails (Priority: P1)

As a data engineer running the extract nightly, I want the "extracted up to here" marker of each CRM model to move forward only once that model's data has safely reached the destination, so that an interrupted or failed run is simply repeated from the same point.

**Why this priority**: Silent data loss is the core risk. Without this guarantee a scheduled run cannot be trusted, whatever else is improved.

**Independent Test**: Run an extract where the delivery step fails (or is skipped) and check that the marker is unchanged and the next run re-extracts the same records.

**Acceptance Scenarios**:

1. **Given** a model with new CRM records, **When** the run extracts them but is interrupted before delivery, **Then** the model's marker is unchanged and the next run extracts the same records again.
2. **Given** a run started without a delivery destination, **When** it completes, **Then** local files are written and no model's marker changes.
3. **Given** several models where delivery succeeds for the first and fails for the second, **When** the run ends, **Then** only the first model's marker advanced.
4. **Given** a successful delivery of a model's file, **When** the run ends, **Then** that model's marker reflects the newest change in the delivered file.

---

### User Story 2 - Temporary CRM errors do not fail the run (Priority: P1)

As a data engineer, I want temporary problems (timeouts, "too many requests", server errors) retried automatically with increasing waits, while a bad API key stops the run immediately, so that a brief Odoo outage doesn't break the night's extract but a real misconfiguration is reported at once.

**Why this priority**: Equal to Story 1 for unattended operation: transient failures are the most common cause of failed scheduled runs.

**Independent Test**: Simulate two server-unavailable responses followed by a success and verify the run completes with two retries recorded; simulate an authentication rejection and verify no retry happens.

**Acceptance Scenarios**:

1. **Given** the CRM answers "service unavailable" twice and then succeeds, **When** the run executes, **Then** it completes normally and the log shows exactly two retries.
2. **Given** the CRM keeps failing with a temporary error, **When** the retry limit is reached, **Then** the run fails with a clear error and no marker advances for the affected model.
3. **Given** the CRM rejects the API key with a credential rejection, **When** a request is made, **Then** the run fails immediately with no retry and a message that points to the credentials.
4. **Given** a timeout or a rate-limit response, **When** the request is made, **Then** it is retried like any other temporary error.

---

### User Story 3 - Each run leaves a machine-readable trace (Priority: P2)

As a data engineer, I want one structured log line per significant event (per model: records read, file written, delivery result, duration), so that I can audit what a nightly run did and spot problems without re-running it.

**Why this priority**: It makes Stories 1 and 2 observable, but the extract is correct without it.

**Independent Test**: Run an extract and parse every log entry as a structured, machine-parseable record; check that each model has entries with the required fields.

**Acceptance Scenarios**:

1. **Given** a completed run, **When** the log is read, **Then** every entry is a structured, machine-parseable record and each model reports records read, file written, delivery result and duration.
2. **Given** a retried request, **When** the log is read, **Then** each retry appears as its own entry with the reason and the wait applied.
3. **Given** any run, including failing ones, **When** logs and error messages are inspected, **Then** the API key never appears.

---

### User Story 4 - Extractor behaviour is verified by automated tests (Priority: P2)

As a maintainer, I want automated tests against a simulated CRM so that changes to the extractor are checked without a live Odoo server.

**Why this priority**: Protects Stories 1–3 against regressions; delivers no runtime value on its own.

**Independent Test**: Run the test suite with no network access; it passes and reports at least 80% coverage of the Odoo extractor code.

**Acceptance Scenarios**:

1. **Given** simulated CRM responses, **When** tests run, **Then** they cover: many-to-one fields (id and name), many-to-many fields, "false" values becoming empty, multi-page reads, marker handling, and retry behaviour.
2. **Given** the test suite, **When** it runs in CI, **Then** coverage of the Odoo extractor code is at least 80%.
3. **Given** a failing run with a recognisable fake API key, **When** the tests inspect all logs and error messages, **Then** the key is found nowhere.

---

### Edge Cases

- The CRM returns no changed records for a model: no empty file is delivered, the marker is unchanged, and the log says zero records.
- The run is interrupted after some pages of a model were read: nothing is delivered for that model and its marker is unchanged.
- Delivery fails after a file was written locally: the marker is unchanged; the next run re-extracts and delivers again (duplicate records downstream are acceptable and must be handled by deduplication on record id).
- The marker file is missing or corrupt: behaviour matches a first run (full extract) and the log says so.
- A retry-after hint accompanies a rate-limit response: it is respected, bounded by a maximum wait.
- Hard deletes in Odoo remain uncaptured (existing, out of scope).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST retry requests that fail with a timeout, a rate-limit response or a server-side error, with waits that grow after each attempt, up to a configurable maximum number of attempts.
- **FR-002**: The system MUST NOT retry credential rejections and MUST fail immediately with a message that identifies a credentials problem.
- **FR-003**: Other client-side errors MUST NOT be retried and MUST fail with a clear message.
- **FR-004**: After exhausting retries the system MUST fail the run with an error stating the cause and the number of attempts.
- **FR-005**: The system MUST emit structured, machine-parseable log entries, one per event, including for each model: model name, records read, file written, delivery result and duration; and for each retry: reason, attempt number and wait.
- **FR-006**: The system MUST advance a model's marker only after that model's file has been successfully delivered to the destination.
- **FR-007**: The system MUST NOT change any marker when no delivery destination is given.
- **FR-008**: A failure on one model MUST NOT prevent markers of models already delivered from being saved, and MUST cause the run to end with a failing outcome visible to the scheduler, with the log stating which model failed and why.
- **FR-009**: The marker MUST be persisted so that a crash between two models leaves previously saved markers intact (no partial or corrupted marker file).
- **FR-010**: The API key MUST NOT appear in any log entry, error message or exception text.
- **FR-011**: Existing normalisation behaviour MUST be preserved and tested: many-to-one fields become id and name columns, many-to-many fields are kept as lists of ids, and "false" becomes empty.
- **FR-012**: Multi-page reads MUST be tested to return all records exactly once.
- **FR-013**: An automated test suite using a simulated CRM, runnable without network access, MUST cover FR-001 to FR-012 and reach at least 80% coverage of the Odoo extractor code (the seed script is not in the measured set).

### Key Entities

- **Model extract**: One CRM model's changed records in one run; has record count, output file, delivery result and duration.
- **Marker (watermark)**: Per-model "latest change already delivered" timestamp; moves only after confirmed delivery.
- **Run log entry**: A single structured, machine-parseable record describing an event (model result, retry, failure) with a timestamp.
- **Retry event**: A recorded decision to repeat a request, with reason, attempt number and wait.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After a run interrupted between extraction and delivery, 100% of the records changed since the previous successful delivery are present in the next run's output.
- **SC-002**: A run without a delivery destination leaves every marker byte-for-byte unchanged.
- **SC-003**: With two temporary failures followed by a success, the run completes without manual intervention and the log shows exactly two retries.
- **SC-004**: A rejected API key stops the run on the first failed request, with zero retries, and the message identifies the problem as credentials.
- **SC-005**: 100% of log entries from a run parse as structured, machine-parseable records, and every extracted model has its records read, delivery result and duration reported.
- **SC-006**: The API key is absent from 100% of logs and error messages in tested success and failure scenarios.
- **SC-007**: Automated tests pass without network access and cover at least 80% of the Odoo extractor code (the seed script is not in the measured set).

## Assumptions

- Duplicate records after a re-extract are acceptable; downstream silver tables already deduplicate by record id.
- Default retry policy (e.g. 5 attempts, 1 s doubling, capped at about 30 s) is configurable; exact defaults are decided at planning.
- Logs are written as structured, machine-parseable entries (one per event); a log file is out of scope.
- Hard deletes in Odoo stay uncaptured (existing limitation).
- Scope is limited to the Odoo client, the extract script and their tests; the seed script, pipeline and Databricks side are unchanged.
- The tests and a coverage gate run as part of the existing automated checks.
