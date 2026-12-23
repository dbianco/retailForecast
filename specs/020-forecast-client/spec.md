# Feature Specification: Forecast Client, Enriched Event and Prediction Demo

**Feature Branch**: `feature/F13b-F14b-optional-extensions`

**Created**: 2026-12-23

**Status**: Completed (2026-12-23), workspace gates pending

**Input**: User description: "F14b. Spring Boot forecast-client + enriched event + Streamlit demo (optional)" (full text: `docs/plan.md`, section F14b).

## User Scenarios & Testing *(mandatory)*

The user is an engineer who has walked F11 (point-of-sale adapter) and F14 (forecast endpoint). No endpoint is deployed anywhere, so every story runs on a laptop against a committed **stand-in** that speaks the endpoint's request and response contract. Running against a real endpoint is a workspace step and stays NOT RUN.

"Triplet" means `forecast_units`, `p10`, `p90`: the forecast of one product in one store for one whole day, and its range.

### User Story 1 - Sales events arrive with their forecast (Priority: P1)

The engineer switches enrichment on, runs a backfill and reads, on a second topic, each sale line together with the forecast for its store, product and day.

**Why this priority**: It closes the model-over-Kafka loop, which is the reason for the feature.

**Independent Test**: Start the local broker and the stand-in, run a one-day backfill with enrichment on and read both topics.

**Acceptance Scenarios**:

1. **Given** enrichment on and a date inside the served window, **When** a backfill runs, **Then** each line published to `retail.sales.line.v1` has one event on `retail.sales.forecast.v1` with the same `basket_id` key and the same store and product, carrying the triplet.
2. **Given** several lines of the same store, product and day, **When** they are enriched, **Then** the endpoint is asked for that combination once and every line carries the same triplet.
3. **Given** dates outside the served window, **When** the backfill runs, **Then** those lines are still published to the first topic, no enriched event is made for them, the run summary counts them and the run does not fail for that reason.
4. **Given** the endpoint becomes unreachable during a run, **When** the run ends, **Then** the first topic holds every line it would have held without enrichment, the summary counts the lines that got no forecast and the exit code is 1.

---

### User Story 2 - Nothing changes when enrichment is off (Priority: P1)

An engineer who did not do F14 runs the adapter exactly as before.

**Why this priority**: The extension is opt-in; it must not put the core tutorial at risk.

**Independent Test**: Run the F11 tests and a backfill with the switch unset, then with it set to `false`.

**Acceptance Scenarios**:

1. **Given** the switch unset or `false`, **When** a backfill runs, **Then** only `retail.sales.line.v1` receives events, with the same keys and values as F11, and no endpoint setting is read or required.
2. **Given** the switch unset or `false`, **When** the run starts, **Then** no forecast endpoint and no second topic or schema needs to exist.

---

### User Story 3 - See one prediction end to end (Priority: P2)

The engineer opens a one-form app, chooses a store, a product and a day, and sees the point forecast, the range and the feature row behind it.

**Why this priority**: It makes the lookup visible, but the event flow stands without it.

**Independent Test**: Start the app against the stand-in and submit the form for a date inside the window and one outside it.

**Acceptance Scenarios**:

1. **Given** the app and the stand-in, **When** the engineer submits a valid store, product and day, **Then** the point forecast, the range and the feature row for that key are shown.
2. **Given** a date outside the served window, **When** it is submitted, **Then** the refusal is shown in words and no number appears.
3. **Given** the answers come from the stand-in, **When** they are shown, **Then** the screen says they are not the champion model's.
4. **Given** the feature row cannot be read (no permission, or none for that key) but the prediction succeeded, **When** the result is shown, **Then** the prediction appears and the row is reported as unavailable; no values are made up.

---

### Edge Cases

- One refused record fails a whole multi-record request: one bad or out-of-window key must not cost the other keys their forecast.
- The first call after the endpoint has been idle is slow (cold start): the adapter waits for it and retries, not counting it as a failure at once. The demo makes one attempt with a 60 s timeout, and after a temporary failure the user submits again.
- Credentials are missing or rejected: the run stops with exit code 2 before publishing anything.
- The token expires during a long run: the lines left are counted as not enriched and the run fails with a message saying so.
- The daily refresh moves the window or the model while answers are cached: a cached triplet may be up to 24 hours old.
- The adapter is stopped while waiting for the endpoint: shutdown keeps F11's 30-second limit and exit codes.
- The enriched topic or its schema is missing when enrichment is on: a configuration error before anything is published.

## Requirements *(mandatory)*

### Functional Requirements

**Switch and F11 behaviour**

- **FR-001**: `ADAPTER_ENRICH_FORECAST` (`true` or `false`, default `false`) MUST control enrichment; any other value is a configuration error (exit 2).
- **FR-002**: With enrichment off, the adapter MUST behave as F11 and F13 specify: same events, keys, exit codes, shutdown and metrics.
- **FR-003**: With enrichment on, `retail.sales.line.v1` MUST receive the same events as with it off. A failure to enrich MUST NOT drop, change or duplicate a line on that topic.

**Forecast client**

- **FR-004**: A `forecast-client` module under `adapters/pos-adapter/` MUST send the F14 request (`dataframe_records` of `store_id`, `product_id`, `sale_date` as `YYYY-MM-DD`) and read the F14 response (`predictions` of the triplet).
- **FR-005**: `sale_date` MUST be the UTC date of the line's `event_ts`.
- **FR-006**: Answers MUST be cached in memory for 24 hours, keyed by `(store_id, product_id, sale_date)`. A refusal of a key (out of window, no features) is cached too; a temporary or authentication failure is not.
- **FR-007**: Temporary failures and cold starts MUST be retried within a bounded time; refusals and authentication failures MUST NOT be retried.
- **FR-008**: The client MUST require `https` for any host other than the local machine, and MUST NOT log the token.

**Enriched event**

- **FR-009**: The contract `retail.sales.forecast.v1` MUST be committed in `contracts/events/` with the same companions as the F11 contract (JSON Schema copy, contract document) and the same compatibility checks.
- **FR-010**: Each event MUST carry `basket_id` (also the record key), `store_id`, `product_id`, `sale_date`, `event_ts`, `forecast_units`, `p10`, `p90` and a `forecast_source` that tells a stand-in answer from an endpoint answer.
- **FR-011**: The contract document MUST state that the triplet is per store, product and day, repeated on every matching line, so it MUST NOT be summed over events, and that it is an analytical signal, not a financial one.
- **FR-012**: The run summary MUST report enriched events published and lines not enriched, by reason.
- **FR-013**: In cloud mode the adapter MUST NOT register the schema or create the topic; the README MUST give the administrator's commands and the extra rights (write on the second topic, read on its subject).

**Stand-in**

- **FR-014**: A committed stand-in MUST serve the F14 contract on the local machine only, with no account or workspace: same request shape, response shape, date window and refusal messages as the served model, plus the feature row for a key.
- **FR-015**: Its refusals MUST be tied to the F14 code (`src/serving_lib.py`) by a test, so that a change of the contract fails the checks.

**Demo app**

- **FR-016**: `apps/forecast_demo/` MUST have one form (store, product, day) showing the point forecast, the range and the feature row, and MUST run offline against the stand-in by default, that is, when no endpoint URL is set in the environment or `.env`; the documented walkthrough sets the stand-in URL itself, so that a URL in `.env` is not used.
- **FR-017**: The feature row MUST be labelled by where it came from. Against a real endpoint it is read from `pos_forecast_features` with the walker's own identity (never the `DEFAULT` profile) and described as the offline row for the same key, not as the row the endpoint looked up.

**Security, tests, documentation**

- **FR-018**: The endpoint URL and token MUST come from the ignored `.env` (`FORECAST_ENDPOINT_URL`, `FORECAST_ENDPOINT_TOKEN`, already used by F14); `.env.example` MUST document every new setting.
- **FR-019**: The adapter and the demo MUST use an identity that can only invoke the endpoint and read what F14 already grants it; this feature grants nothing new on the workspace.
- **FR-020**: Client, adapter, stand-in and app MUST be tested in CI with no broker, registry, workspace or credentials.
- **FR-021**: The README MUST describe the local walkthrough, the switch and the workspace variant, marked NOT RUN.
- **FR-022**: Workspace and Confluent Cloud steps MUST be listed as NOT RUN in `gates.md`; nothing may claim they work.

### Key Entities

- **Forecast request**: store, product, day.
- **Forecast answer**: the triplet, or a refusal with its reason.
- **Enriched sale event**: a sale line's identity plus the answer for its store, product and day, and the answer's source.
- **Feature row**: the model inputs of one store, product and day.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With enrichment on, for a day inside the window, 100% of published lines have exactly one enriched event with the same key.
- **SC-002**: With enrichment off, the events published are identical to those of the current adapter.
- **SC-003**: An engineer with F11 working sees an enriched event and a prediction on screen within 15 minutes, with no account.
- **SC-004**: The default seven-day backfill with enrichment on finishes against the stand-in within twice the time it takes with enrichment off.
- **SC-005**: No credential appears in the repository, an event or a log line.

## Where the plan entry does not match the code

Checked against the current code on 2026-12-23. Each item states what this spec does instead.

1. **The endpoint does not return the looked-up row.** The served model answers with the triplet only (`serving_lib.score`); the lookup happens inside the endpoint. "The feature row the endpoint looked up" cannot be taken from the response. FR-017 shows the offline row for the same key; it can differ from the online copy between a table build and its publish.
2. **The scoring principal reads no offline rows in enforced mode.** `pos_forecast_features` has a region row filter and F14 expects that principal to see zero rows (`scripts/f14_smoke_test.py`, mode `invoke`). The online copy is closed to `PUBLIC`. Hence the walker's own identity in FR-017.
3. **"Invoke-only" is not quite what F14 grants.** `serving_lib.access_plan` gives the scoring principal `CAN_QUERY` and `SELECT` on the feature table. Only it and `retail-hq` may call the endpoint, and every `serving/` deploy sets that list again, so a separate "adapter principal" added by hand would lose its access. The adapter therefore uses the scoring principal.
4. **Only 56 days can be scored.** With the committed data, 2026-11-03 to 2026-12-28; the adapter can replay from 2025-01-01. The default range (2026-11-24 to 2026-11-30) is inside. Those dates are in-sample, so the triplet says nothing about accuracy.
5. **A forecast is not per basket.** It is per store, product and day (FR-011).
6. **One bad record fails a multi-record request**, so batching needs a way to isolate it.
7. **The default run has 3,316 distinct keys** (12 stores, 40 products, 7 days). One call per key is heavy for a Free Edition endpoint; planning must batch or bound the calls. Quota and latency have never been measured.
8. **The cache lives only as long as the process.** The adapter runs a backfill and exits, so 24 hours rarely expires. The response carries no model version, so a redeploy cannot be noticed.
9. **There is no F9 "local wrapper".** `apps/forecast_review/` has no local demo mode; the only patching of its data sources is in `tests/forecast_review/test_app_screen.py` (with `fakes.py`). The nearest real pattern for an offline demo is F15's mode setting in `apps/catalog_search/`. FR-016 follows that; its screen tests may patch as F9's do.
10. **"Touches" is incomplete.** Also needed: `settings.gradle` and the adapter build (a new module), the adapter's sources, `docker-compose.kafka.yml` (topic auto-creation is off), `.env.example`, and the contract's `.schema.json` and `.md`.
11. **No endpoint is deployed and nothing of F14 has run**, so the plan's acceptance criteria can only be shown against the stand-in.

## Assumptions

- Enrichment is best effort beside the F11 topic: not atomic with it, and a replay repeats enriched events as it repeats lines.
- F12's ingest and F13's two counters stay on the first topic only; the enriched topic has no consumer in this feature.
- The token is a short-lived one the walker pastes into `.env`; obtaining and renewing it automatically is out of scope.
- The stand-in's numbers need not match the champion's; how it computes them and builds its feature rows is for planning.
- The demo app runs on the walker's machine only; it is not deployed as a Databricks App. The endpoint is chain-wide, so whoever holds the token can ask about any store.
- Dependencies: F11 (adapter, local broker and registry), F14 (request and response contract, feature table).

## Out of scope

Deploying or changing the F14 endpoint or bundles, a stream job that reads the enriched topic, persistent cache, metrics or alerts for enrichment, and any change to the model.
