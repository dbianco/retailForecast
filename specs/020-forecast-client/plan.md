# Implementation Plan: Forecast client, enriched event and prediction demo

**Branch**: `feature/F13b-F14b-optional-extensions` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

**Note**: `.specify/` has no scripts, templates or constitution; the structure follows specs 013 and 018, with no
constitution check.

## Summary

With `ADAPTER_ENRICH_FORECAST=true`, the point-of-sale adapter asks the F14 endpoint once per store, product and day, in
batches per day, and publishes one `retail.sales.forecast.v1` event per sale line beside the unchanged F11 event. A small
Streamlit form shows one prediction and its feature row. Everything runs on a laptop against a committed stand-in that
answers through `serving_lib.score`, the code of the served model. Every workspace and Confluent Cloud step is NOT RUN.

## Technical Context

**Language/Version**: Java 21 (adapter, client); Python 3.9+ (stand-in, demo)

**Primary Dependencies**: Java `java.net.http` and Jackson (version from the Spring Boot 3.5.16 BOM), Kafka and Confluent
libraries already in the adapter. Python: streamlit 1.69.0, pandas, numpy, scikit-learn, requests (pins of
`requirements-test.txt`); `databricks-sql-connector` and `databricks-sdk` for the workspace row read only

**Storage**: the F11 local broker and registry; an in-memory cache in the adapter; nothing persistent

**Testing**: JUnit with `MockProducer` and a fake HTTP transport; pytest with Streamlit's `AppTest`; no broker,
registry, workspace or credentials

**Target Platform**: a laptop with Docker; workspace and Confluent Cloud variants unrun

**Project Type**: extension of a CLI producer, plus a local web form

**Performance Goals**: default week with enrichment within twice the time without (SC-004, measured by hand)

**Constraints**: F11 and F13 behaviour unchanged with the switch off; stop within 30 s; no new workspace grant; never the
`DEFAULT` profile; no data to an external service

**Scale/Scope**: default range 3,316 distinct keys, at most 480 a day, about 35 requests of up to 100 records

## Rules checked (CLAUDE.md)

| Rule | Result |
| --- | --- |
| Code, comments, logs and test names in English | pass |
| Row filters and object-by-object grants for new tables | not applicable: no table is created |
| F7b: no claim of regional control in `open` mode | pass: the endpoint is chain-wide and the text says so |
| Shutdown only through `ShutdownCoordinator` | pass: no new hook; waits watch the stop flag |
| Contract is BACKWARD, `.schema.json` copy kept equal | pass: [contracts/enriched-event.md](./contracts/enriched-event.md) |
| `forecast_units` / revenue never mixed or summed over events | pass: stated in the contract document |
| Logic testable without a workspace | pass |
| Free Edition limits considered | open: gates W2, W4 |

## Project Structure

```text
specs/020-forecast-client/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/   configuration.md, forecast-endpoint.md, enriched-event.md, demo-screen.md
└── gates.md     written during implementation (list below)

adapters/pos-adapter/forecast-client/       new Gradle module :pos-adapter:forecast-client (no Spring context)
adapters/pos-adapter/build.gradle           changed: depend on the module, run its tests, copy the second schema
adapters/pos-adapter/src/main/java/...      changed: AdapterProperties, BackfillJob, BackfillRunner, RunSummary,
                                            EventContract, tools/PrintEvents; new enrich/ package
adapters/pos-adapter/README.md              changed
settings.gradle                             changed: include the module
contracts/events/retail.sales.forecast.v1.{avsc,schema.json,md}     new
docker-compose.kafka.yml                    changed: create-topics also creates the second topic
.env.example                                changed
apps/forecast_demo/                         new: app.py, demo_service.py, demo_settings.py, demo_sources.py,
                                            standin.py, requirements.txt
tests/forecast_demo/                        new
tests/fixtures/forecast_endpoint_contract.json   new: read by Python and Java tests
pyproject.toml                              changed: pythonpath, coverage source and omit, ruff src
README.md, CLAUDE.md                        changed
```

Unchanged: `src/`, `serving/`, `databricks.yml`, `.github/workflows/ci.yml`.

**Structure Decision**: the client is a plain library module, so its cache, retry and batch rules are tested with no
Spring context or Kafka. Module names in `apps/forecast_demo/` carry a `demo_` prefix because `pythonpath` already puts
`settings.py`, `backends.py` and `app.py` of other apps on it.

## Design

1. **Switch** (FR-001, FR-002): off builds a no-op enrichment; no endpoint setting is read, no second producer, no new
   summary field. [contracts/configuration.md](./contracts/configuration.md).
2. **Flow** (FR-003): preflight, then per day: look up the day's distinct keys, then for each line publish the F11 event
   and, when there is an answer, the enriched event. The enriched events use a **second producer** with their own
   counters, so their failures neither stop nor block line publishing. Research R2.
3. **Client** (FR-004 to FR-008): batches of one date and up to 100 keys; a horizon refusal settles the date; a
   "no features" refusal is bisected; temporary failures retry inside 180 s; after one call ends unavailable the client
   stops calling for the rest of the run. [contracts/forecast-endpoint.md](./contracts/forecast-endpoint.md).
4. **Event** (FR-009 to FR-011, FR-013): [contracts/enriched-event.md](./contracts/enriched-event.md).
5. **Stand-in** (FR-014, FR-015): builds the 56-day window from `data/` with `forecast_lib` and `serving_lib`, and
   answers through `serving_lib.score` with three rule-based stand-in models. Research R6.
6. **Demo** (FR-016, FR-017): [contracts/demo-screen.md](./contracts/demo-screen.md).
7. **Exit codes** (FR-012): table in [contracts/configuration.md](./contracts/configuration.md).

## The five review warnings, settled here

`spec.md` and the review are not edited; where they differ, this plan is what tasks follow.

1. **FR-019 against FR-017**: both the adapter and the demo call the endpoint with the scoring principal's token
   (`FORECAST_ENDPOINT_TOKEN`). Only the demo's feature-row read uses the walker's named profile, which is not
   invoke-only. Nothing new is granted.
2. **SC-001**: read as "one enriched event per published line": for each `(basket_id, product_id)` the second topic has
   as many events as the first. `basket_id` alone is shared by a basket. In the committed data the pair is unique
   (research R8), but the reader does not de-duplicate, so the test compares counts.
3. **"No features" inside the window**: counted as `not_enriched_no_features` and **the run exits 1**. The committed
   data has a row for every key of the window, so this means missing rows or lookups failing behind a Ready endpoint.
   Out of window stays exit 0.
4. **FR-015**: extended to request fields, response fields, date window and refusals. The stand-in runs the real checks,
   and one fixture file ties the Python code to the Java client (research R7).
5. **Implementation names in the spec**: they name an existing external contract or are code evidence. They are accepted;
   the implementation choices are made in this plan.

## Choices listed in the spec checklist

| Choice | Decision | Research |
| --- | --- | --- |
| Demo's feature row | stand-in: its own row; real endpoint: offline row of `pos_forecast_features`, read with the walker's profile | R9 |
| Identity and token | scoring principal's short-lived token for invocation, pasted into `.env`; walker only for the row | R10 |
| Exit code on enrichment failure | 1; 2 only when configuration or credentials fail before anything is published | R5 |
| `forecast_source` | string `standin` for a loopback endpoint, else `endpoint` | R11 |

## Where the plan entry does not match the code

The eleven items of the spec's section were checked again and hold. Found in planning (research R12):

- `./gradlew :pos-adapter:test` does not run a nested module's tests; the adapter build must make it do so.
- `JsonSchemaParityTest` names the line contract only and has no mapping for `double`.
- `printEvents` prints a fixed list of line fields, so it cannot show the second topic without a change.
- `create-topics` creates one topic; auto-creation is off.
- The entry says "Spring Boot forecast-client"; the module needs no Spring and uses only the Boot version list.

## Gates (for `gates.md`; all NOT RUN)

| Gate | Check |
| --- | --- |
| S0 | Track B smoke test (tasks.md T000): the F14 endpoint on Free Edition answers from a laptop |
| W1 | real endpoint accepts the client's request; response read; token of the scoring principal works |
| W2 | a horizon and a "no features" refusal arrive as HTTP 400 whose message contains the `serving_lib` text |
| W3 | the demo reads the offline row with a named profile in `enforced` and `open` mode |
| W4 | cold start and a one-week run fit the retry budget and the Free Edition quota; latency measured |
| C1 | Confluent Cloud: topic and schema created by an administrator, key with the listed rights, adapter publishes both |

## Complexity Tracking

No rule is broken.
