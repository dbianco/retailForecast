# Feature Specification: Reliable Odoo extractor — retries, logging and unit tests

**Feature Branch**: `nsandrin-clean` (spec directory `002-reliable-odoo-extractor`; no new branch)

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "F2. Reliable Odoo extractor: retries, logging and unit tests. `odoo/odoo_client.py` raises on the first error (no retries, no distinction between temporary and permanent failures) and `odoo/odoo_extract.py` only prints to the console. A scheduled extract needs to survive temporary failures and leave a trace. Also, `extract_state.json` is saved at the end of every run, even without `--volume`, so a run that only wrote local files still moves the watermark. Scope: retry with exponential backoff for timeouts and HTTP 429/5xx; fail fast on 401/403; structured JSON-lines logging (model, records read, file written, upload result, duration); save each model's watermark only after that model's file has been uploaded, and never without `--volume`; unit tests with a mocked JSON-2 API (normalization of many2one, many2many and `false`, pagination, watermark handling, retry behaviour). Acceptance: a run interrupted after extracting but before uploading re-extracts the same records next time; a run without `--volume` leaves the watermark unchanged; two 503 responses followed by a success complete the run and the log shows two retries; test coverage of `odoo/` at least 80%. Security: the API key must never appear in logs or exception messages, with a test that checks this. Touches `odoo/odoo_client.py`, `odoo/odoo_extract.py`, new `tests/odoo/`."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - No CRM change is lost when a run fails or only writes local files (Priority: P1)

A data engineer runs the extract every night. Whatever happens during a run — Odoo goes down halfway, the upload to the lakehouse volume fails, the machine is stopped between extracting and uploading, or someone runs it locally without uploading — the next run picks up every change that has not yet reached the lakehouse volume.

**Why this priority**: Today the "last extracted" point (watermark) moves forward at the end of every run, even when nothing was uploaded. Changes skipped this way never reach the lakehouse and nobody notices. This is silent data loss, the main risk the feature exists to remove.

**Independent Test**: With a simulated Odoo and a simulated volume, run an extract with upload, make the upload fail for one model, and run again: the second run requests and uploads the same records for that model. Separately, run without an upload destination and confirm the saved watermarks are byte-for-byte unchanged.

**Acceptance Scenarios**:

1. **Given** saved watermarks from a previous successful run, **When** a run extracts records for a model but stops before that model's file is uploaded (crash, interruption or upload error), **Then** that model's saved watermark is unchanged and the next run requests the same records again.
2. **Given** saved watermarks, **When** a run is made without an upload destination, **Then** local files are written as before and the saved watermarks are unchanged (the state file is not created if it did not exist, and not rewritten if it did).
3. **Given** a run with an upload destination, **When** a model's file has been uploaded successfully, **Then** that model's watermark is saved immediately, before the next model is processed, so a later failure in the same run does not undo it.
4. **Given** a model with no changed records in this run, **When** the run finishes, **Then** that model's previous watermark is kept (including on a full re-extract).
5. **Given** a failure that stops the run, **When** the run ends, **Then** it exits with a failure status so a scheduler marks the run as failed.

---

### User Story 2 - Temporary Odoo errors do not fail the nightly run; bad credentials fail at once (Priority: P1)

The nightly extract keeps going when Odoo is briefly unavailable or asks the client to slow down, by waiting a little longer between each new attempt. When the API key is wrong or lacks access, the run stops immediately with a clear message instead of retrying for minutes.

**Why this priority**: Temporary errors (timeouts, overloaded or restarting server, rate limits) are the most common cause of a failed scheduled run. Retrying permanent errors only delays the alert, so the two must be told apart. Together with Story 1 this makes an unattended nightly run safe.

**Independent Test**: Against a simulated Odoo that answers "service unavailable" twice and then succeeds, run the extract and confirm it completes and the log records two retries. Against one that answers "unauthorized", confirm the run fails after one attempt.

**Acceptance Scenarios**:

1. **Given** Odoo answers a request with "service unavailable" (503) twice and then succeeds, **When** the extract runs, **Then** the run completes successfully and the log contains exactly two retry entries for that request.
2. **Given** a request times out, or the connection cannot be established or is dropped, or Odoo answers "too many requests" (429) or any other 5xx status, **When** the extract runs, **Then** the request is retried with an increasing wait between attempts.
3. **Given** Odoo answers "too many requests" with an indication of how long to wait, **When** the request is retried, **Then** the client waits at least that long (up to the maximum wait).
4. **Given** Odoo answers "unauthorized" (401) or "forbidden" (403), **When** the extract runs, **Then** the request is not retried, the run stops with a message that says the API key was rejected or lacks access, and the exit status is a failure.
5. **Given** Odoo answers any other client error (for example 400 or 404), **When** the extract runs, **Then** the request is not retried and the error message names the model, the operation and the status.
6. **Given** a temporary error persists past the maximum number of attempts, **When** the last attempt fails, **Then** the run stops with a failure status and a message saying how many attempts were made, and no watermark for the failing model moves.

---

### User Story 3 - Each run leaves a machine-readable trace (Priority: P2)

After a scheduled run, the data engineer can read (or feed into a log tool) one structured line per event: which model was read, how many records, which file was written, whether it was uploaded, how long it took, and every retry or error.

**Why this priority**: Without a trace, a run that "succeeded" with zero records and a run that silently skipped a model look the same. Logging matters less than not losing data (Stories 1–2), but it is how failures are noticed and diagnosed.

**Independent Test**: Run the extract against a simulated Odoo and parse every output line as a structured record; confirm a per-model entry with the required fields and a final run summary.

**Acceptance Scenarios**:

1. **Given** a run, **When** each model finishes, **Then** one structured log line is emitted with: the model, records read, the file written (or none if there were no changes), the upload result (uploaded, skipped because no upload destination was given, not needed because no file, failed, or not attempted because extraction failed before a file existed), whether the watermark was saved, and the duration.
2. **Given** a request is retried, **When** the retry happens, **Then** a structured log line records the model, the operation, the attempt number, the reason (status or timeout) and the wait before the next attempt.
3. **Given** a run ends, successfully or not, **When** it ends, **Then** a final summary line records the overall result, the number of models processed, total records, total duration and, on failure, the error.
4. **Given** every log line, **When** it is parsed, **Then** it is a single valid structured record (one per line) with a timestamp and a severity level.

---

### User Story 4 - The extractor's behaviour is protected by automated tests (Priority: P2)

A developer who changes the extractor gets fast, offline tests that check record flattening, pagination, watermark handling, retry behaviour and secret handling, run automatically by the existing test check on every pull request.

**Why this priority**: The extractor has never had tests, and later features (F3, F5) change it again. Tests make Stories 1–3 provable and keep them from regressing; they deliver no runtime value on their own.

**Independent Test**: Run the test suite with no network access and no Odoo or Databricks credentials; all extractor tests pass and the coverage report for the extractor code is at least 80%.

**Acceptance Scenarios**:

1. **Given** an Odoo record with a many-to-one value `[id, "name"]`, an empty many-to-one (`false`), a many-to-many list, an empty many-to-many (`false`), a non-boolean field set to `false` and a boolean field set to `false`, **When** it is flattened, **Then** the result has `<field>` = id and `<field>_name` = name, both null for the empty many-to-one, a list of ids, an empty list, null, and `false` respectively.
2. **Given** a model with more records than one page, including an exact multiple of the page size, **When** it is extracted, **Then** every record is returned exactly once and the extractor stops requesting pages after the last one.
3. **Given** a saved watermark for a model, **When** the model is extracted, **Then** the request asks only for records changed at or after that watermark; and with a full re-extract it asks for all records.
4. **Given** the retry, fail-fast and watermark scenarios in Stories 1 and 2, **When** the tests run, **Then** each scenario is covered by at least one test, without real waiting.
5. **Given** a known API key used by the tests, **When** every captured log line and every error message produced in the success, retry, fail-fast and exhausted-retry scenarios is inspected, **Then** the key does not appear in any of them.
6. **Given** the test suite, **When** it runs, **Then** it makes no network calls to Odoo or Databricks and does not read the developer's local Odoo credentials file.

---

### Edge Cases

- **Crash after upload, before the watermark is saved**: the next run re-extracts and re-uploads that model's records. Duplicates are acceptable; the downstream pipeline already deduplicates (the extract already uses "changed at or after" for the same reason).
- **Upload succeeds for some models and fails for one**: models uploaded before the failure keep their new watermarks; the failing model and any not yet processed keep their old ones; the run exits with failure.
- **Full re-extract (`--full`) with no changes in a model**: the model's previous watermark must not be erased (today the whole state is rebuilt from scratch, so such a model would lose its watermark).
- **Full re-extract without an upload destination**: files are written, no watermark is touched.
- **Records without a change timestamp**: they are written and uploaded, but do not affect the watermark; if no record in the batch has one, the previous watermark is kept.
- **Corrupt or unreadable state file**: the run stops with a clear error rather than silently treating it as empty (which would trigger an unintended full re-extract) — unless a full re-extract was requested.
- **Retry hint in a 429 response that is missing, malformed or very large**: fall back to the normal backoff; never wait longer than the maximum wait.
- **Error response body containing the request headers or the API key**: the key is masked before the message is logged or raised.
- **Odoo returns a successful status with a body that is not valid JSON**: treated as a permanent error for that request (not retried), with a message that does not include the key.
- **Missing API key**: the run stops before any request, with the existing "set the API key" message.
- **Write operations** (for example record creation in the seed script, which shares the client): not retried automatically, because a timed-out create may already have been applied and a retry could duplicate data.

## Requirements *(mandatory)*

### Functional Requirements

**Watermark and upload safety**

- **FR-001**: The extractor MUST NOT create, modify or rewrite the saved watermarks when no upload destination is given.
- **FR-002**: When an upload destination is given, the extractor MUST upload each model's file before moving that model's watermark, and MUST save that model's new watermark durably right after its upload succeeds, before processing the next model.
- **FR-003**: A model's new watermark MUST be the latest change timestamp among the records uploaded for that model in this run; models with no records (or no timestamps) MUST keep their previous watermark, including on a full re-extract.
- **FR-004**: Saving the watermark state MUST NOT leave a partially written state file if the process stops while saving.
- **FR-005**: If the saved state cannot be read, the run MUST stop with a clear error unless a full re-extract was requested.
- **FR-006**: Any failure that stops the run (extraction, upload, state) MUST end the process with a failure exit status.

**Retries and errors**

- **FR-007**: Read requests to Odoo MUST be retried when they time out, when the connection cannot be established or is dropped, and when Odoo answers 429 or any 5xx status.
- **FR-008**: The wait between attempts MUST grow exponentially, with a maximum number of attempts, a maximum wait per attempt and random jitter; the defaults MUST let two consecutive 503 responses be absorbed, and MUST be adjustable without code changes. A server-provided "retry after" hint on 429 MUST be honoured up to the maximum wait.
- **FR-009**: Responses 401 and 403 MUST NOT be retried; the error MUST state that the API key was rejected or lacks access to the model.
- **FR-010**: Other 4xx responses and successful responses whose body cannot be read MUST NOT be retried; the error MUST name the model, operation and status.
- **FR-011**: When attempts are exhausted, the error MUST name the model, operation, last failure reason and number of attempts.
- **FR-012**: Write operations (anything other than reading data and field definitions) MUST NOT be retried automatically by default.

**Structured logging**

- **FR-013**: The extractor MUST write its progress as structured log lines, one record per line, each with a timestamp, a severity level and an event name, replacing the current free-text console output.
- **FR-014**: For each model the extractor MUST log: model, records read, file written (or none), upload result (uploaded / skipped–no destination / not needed–no file / failed / not attempted (extraction failed before a file existed)), whether the watermark was saved, and duration.
- **FR-015**: Each retry MUST be logged with model, operation, attempt number, reason and the wait before the next attempt; a run where Odoo answers 503 twice and then succeeds MUST show exactly two retry entries for that request.
- **FR-016**: Each run MUST end with a summary log line (result, models processed, total records, total duration, and the error if any), also when the run fails.

**Secrets**

- **FR-017**: The API key MUST NOT appear in any log line, error message or exception raised by the client or extractor, including messages built from Odoo's error responses; any occurrence MUST be masked.

**Tests**

- **FR-018**: Automated tests MUST cover, against a simulated Odoo API and a simulated upload destination: flattening of many-to-one, many-to-many, one-to-many, `false` on non-boolean and boolean fields; pagination (including an exact multiple of the page size and an empty result); incremental versus full extraction requests; every watermark rule in FR-001 to FR-005; every retry and fail-fast rule in FR-007 to FR-012; the logging fields in FR-014 to FR-016; and the secret rule in FR-017.
- **FR-019**: The tests MUST run offline, without real waits, without Odoo or Databricks credentials, and without reading a developer's local Odoo credentials file; they MUST run as part of the existing automated test check on pull requests.
- **FR-020**: Line coverage of the extractor code (the Odoo client and the extract script) by the automated tests MUST be at least 80%, and falling below it MUST fail the test check.
- **FR-021**: Any new test-only dependency MUST be added to the pinned test requirements; the runtime requirements of the Odoo folder MUST NOT gain new dependencies beyond what is already listed.

**Unchanged behaviour**

- **FR-022**: The command-line options (`--out`, `--volume`, `--state`, `--full`), the output file layout and naming, the flattened record format (including `_extracted_at`), the list of models and fields, and the "changed at or after" incremental rule MUST stay as they are.
- **FR-023**: The extractor's usage text MUST describe the new watermark rule (moves only after upload; never without an upload destination) and how to read the log output.

### Key Entities

- **Watermark state**: per model, the latest Odoo change timestamp already delivered to the lakehouse volume; read at the start of a run and updated one model at a time, only after that model's upload.
- **Model extract file**: one file of flattened records per model per run, written locally and, when an upload destination is given, uploaded to the volume.
- **Log event**: one structured record describing a model result, a retry, an error or the run summary.
- **Retry policy**: which failures are temporary, the maximum attempts, the backoff growth, the maximum wait and the jitter.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a simulated run that stops after extracting and before uploading, 100% of the records extracted in that run are requested again by the next run.
- **SC-002**: A run without an upload destination leaves the saved watermarks byte-for-byte identical in 100% of tested cases.
- **SC-003**: A run facing two "service unavailable" answers followed by a success completes successfully, and its log contains exactly two retry entries.
- **SC-004**: A run with a rejected API key fails after exactly one request to Odoo, well under 5 seconds.
- **SC-005**: Every line the extractor writes during a run can be parsed as a structured record; each model processed has exactly one result line with all six required fields.
- **SC-006**: The API key appears in 0 log lines and 0 error messages across all tested scenarios.
- **SC-007**: Line coverage of the extractor code is at least 80%, and the extractor tests add less than 10 seconds to the test check, with no network access.

## Assumptions

- **Coverage scope**: "coverage of `odoo/`" is measured over the files this feature changes, the Odoo client and the extract script. The seed script (`odoo/seed_odoo_crm.py`) is a one-time data loader outside this feature's scope and is excluded from the 80% figure; this exclusion is recorded where the coverage threshold is configured.
- **Defaults for retries**: 5 attempts in total, waits starting near 1 second and doubling, capped at 30 seconds per wait, with jitter; overridable through environment variables. Exact values are a planning decision as long as FR-008 holds.
- **Connection errors** (refused, reset, DNS failure) are treated as temporary, alongside timeouts; this extends the "timeouts" in the description because a restarting Odoo server produces them.
- **Upload retries**: the upload to the volume is not given its own retry loop in this feature; an upload failure stops the run and, thanks to the watermark rule, the next run re-delivers the data. The upload client's own built-in retries, if any, are left as they are.
- **Stop on first failure**: the run stops at the first model that fails (extraction or upload) instead of skipping it and continuing; later models are picked up next run.
- **Log destination**: log lines go to the console (standard error), where a scheduler or job runner captures them; no log file or external log service is added.
- **Duplicates**: the downstream pipeline deduplicates by record id and change timestamp, so re-delivering records after a failure is safe.
- **Seed script**: keeps using the shared client; it gains the fail-fast and clearer error messages but not automatic retries of record creation (FR-012).
- **No live systems**: specification, tests and validation use only simulated Odoo and volume responses; no call to a live Odoo or Databricks workspace is needed.
- **Constitution**: `.specify/memory/constitution.md` is still an unfilled placeholder, so no project principles were applied.
- Hard deletes in Odoo (F3) and new fields or models (F5) are out of scope.
