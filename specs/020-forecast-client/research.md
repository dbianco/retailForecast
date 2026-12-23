# Research: forecast client, enriched event and demo

Findings come from reading the repository on 2026-12-23. Nothing was run against a broker, an endpoint or a workspace.
Items marked **not verified** are assumptions about the platform.

## R1. Keeping the number of calls small

- **Decision**: at the start of each day of the replay, collect the day's distinct `(store_id, product_id, sale_date)`
  keys not in the cache and ask in requests of up to 100 records, all of one date. One request at a time.
- **Rationale**: at most 480 keys a day (12 stores, 40 products), so about 5 requests a day and 35 for the default week,
  instead of 3,316.
- **Alternatives**: one call per key (too many for a Free Edition endpoint); one request per month (a refusal costs more
  to isolate, and a long wait before the first line); parallel calls (not needed, harder to stop).

## R2. Order and isolation of the two topics

- **Decision**: lookups are synchronous, before the day's lines; each line is sent to the line topic first, then its
  enriched event through a second `KafkaProducer` with its own counters. A synchronous error or failed callback there
  stops enriched publishing only.
- **Rationale**: a shared producer shares its buffer and its first-error rule, so a broken second topic could block or
  stop line publishing (FR-003). F13's metrics keep watching the line publisher only.
- **Cost**: a slow endpoint delays lines. It cannot drop them, because the wait is bounded (R4).
- **Alternatives**: a lookup thread and queue (more states at shutdown); a consumer of the line topic (a new service,
  out of scope).

## R3. Refusals in a batch

`check_request` runs its checks in order over all records: fields, date format, horizon, then empty features. So:

- **Out of horizon** depends on the date only. A request holds one date, so every key in it is out of window; none is
  asked again.
- **No features** depends on the key: split the request in halves and ask again until the refused keys stand alone.
  Worst case `2n - 1` requests for `n` keys; with the committed data it never happens.
- Any other HTTP 400 (schema error, `feature schema differs`, unknown text) is not a refusal of a key: it is not cached
  and ends enrichment for the run.
- **Not verified**: that Model Serving returns the `serving_lib` text inside the message of an HTTP 400 (gate W2). The
  client matches by substring, as the platform may wrap it.

Parsing the key list from the "no features" message was rejected: it names at most five keys and its format is not part
of the contract.

## R4. Retries, cold start and stop

- **Decision**: request timeout 60 s; temporary failures (connection error, timeout, 408, 429, 5xx) retry with 1, 2, 4,
  8, then 16 s pauses until 180 s have passed for that call. Then the client is **open** for the rest of the run: no more
  calls, cached answers still used. Waiting and in-flight requests (`sendAsync`) check the stop flag every 100 ms.
- **Rationale**: a dead endpoint costs one budget, not one per batch; a stop is honoured inside F11's limit.
- **Trade-off**: a short outage longer than the budget leaves the rest of the run without enrichment; rerun the range.
- Cold start of a scaled-to-zero endpoint is **not measured** (gate W4); F14's target of under 10 s is also unrun.

## R5. Exit codes

- **Decision**: before anything is published, a missing setting, a missing forecast topic or subject, HTTP 401, 403 or
  404 from the endpoint exit 2. After that, any enrichment failure exits 1, a rejected token included. An endpoint that
  is only unreachable at start does not stop the run: the lines are published and it exits 1.
- **Rationale**: exit 2 keeps F11's meaning "nothing was sent, fix the settings"; after publishing, the run did part of
  its work. The preflight call is one real request for the first store, product and day of the range, so a refusal also
  proves the credentials.
- The forecast topic is checked with `AdminClient.describeTopics`, because `partitionsFor` reports a missing topic as a
  timeout.

## R6. Stand-in

- **Decision**: `apps/forecast_demo/standin.py`, a `ThreadingHTTPServer` bound to `127.0.0.1:8077`. At start it reads
  `data/` (dropping rows the pipeline drops), runs `build_panel`, `add_features` and `serving_lib.feature_window`, giving
  2026-11-03 to 2026-12-28. A request is left-joined to that window and passed to `serving_lib.score` with three
  stand-in models: point = mean of `lag_28` to `lag_49` (0 when all are empty), low = 0.6 x point, high = 1.4 x point.
- **Rationale**: request checks, window, rounding, clipping, response columns and refusal texts are the served model's
  own code, so they cannot drift silently. The rows are real features of the sample data.
- **Alternatives**: a canned JSON mock (copies the contract); training the real models at start (slow, and the numbers
  still would not be the champion's).
- Not reproduced: authentication, latency, cold start, and the override of looked-up columns by extra request fields.

## R7. Tying both languages to the contract

- **Decision**: `tests/fixtures/forecast_endpoint_contract.json` holds a request, a response and each refusal message. A
  pytest builds them from `serving_lib` and fails when they differ; the Java client tests read the same file. The
  adapter's Gradle test declares it as an input.
- **Rationale**: a change in `serving_lib` fails Python first; updating the fixture then fails Java until it follows.
- **Alternative**: Python tests only (the Java client could drift).

## R8. Counting lines and keys

Over `data/sales` with a store and positive units, no `(sale_date, store_id, product_id)` repeats; the default range has
3,316 rows and 3,316 keys (3,319 rows before the store filter). The review's figure of 3,355 did not reproduce.
`BasketBuilder` splits one row into many lines, at most one per basket, so lines far outnumber keys and
`(basket_id, product_id)` is unique for this data.

## R9. Source of the demo's feature row

- **Decision**: loopback endpoint: `GET /feature-row` of the stand-in. Otherwise: a `SELECT` on `pos_forecast_features`
  through a SQL warehouse with `DATABRICKS_PROFILE`, labelled as the offline row for the same key.
- **Rationale**: the served model returns no features. The scoring principal sees no offline rows under the row filter
  in `enforced` mode, and `PUBLIC` is revoked on the online copy.
- In `enforced` mode the walker sees their regions only; another region shows as unavailable.
- **Alternatives**: return features from the served model (changes F14); read the online copy (needs a new grant).

## R10. Identity and token

- **Decision**: invocation uses `FORECAST_ENDPOINT_TOKEN`, a short-lived token of the scoring service principal pasted
  into the root `.env`. No renewal.
- **Rationale**: `serving_lib.access_plan` allows only that principal and `retail-hq`, and every `serving/` deploy resets
  the list, so a separate adapter principal would lose access.

## R11. `forecast_source`

- **Decision**: decided from the URL: host `localhost`, `127.0.0.1` or `[::1]` is `standin`, any other is `endpoint`.
- **Rationale**: no extension of the F14 response, and a local answer can never pass as the champion's.
- **Alternative**: a header sent by the stand-in (a local mock without it would be labelled `endpoint`).

## R12. Build, tests and tooling

- A nested module `adapters/pos-adapter/forecast-client/` is included as `:pos-adapter:forecast-client`;
  `:pos-adapter:test` gets `dependsOn` its `test`, so CI and the documented command need no change.
- `JsonSchemaParityTest` covers both contracts and learns `double` -> `number`.
- `ContractCompatibility` compares every `.avsc` of the base branch, so the new one is protected after merge.
- The F17 drift test scans `apps/` and `adapters/`: the new files must not name its traced tables (they need none).
- The stand-in and demo use packages the `test` CI job already installs.
