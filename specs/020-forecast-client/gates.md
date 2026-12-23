# F14b gates

## Unverified items

Anything listed here was **not run**. No workspace was available.

## Track B smoke test (T000)

| Gate | Check | Result |
| --- | --- | --- |
| S0 | with F14 deployed on Free Edition, the invocations URL answers from a laptop with the scoring principal's token: 200 with one prediction within 180 s for a date in the window, 400 `feature date out of horizon` for one outside it | NOT RUN |

`NOT RUN` does not stop local work. A `FAIL` stops the workspace steps of this feature until the user chooses a scope.

## Workspace and Confluent Cloud gates (plan.md)

| Gate | Check | Result |
| --- | --- | --- |
| W1 | the real endpoint accepts the client's request; the response is read; the scoring principal's token works | NOT RUN |
| W2 | a horizon and a "no features" refusal arrive as HTTP 400 whose message contains the `serving_lib` text | NOT RUN |
| W3 | the demo reads the offline row with a named profile in `enforced` and `open` mode | NOT RUN |
| W4 | cold start and a one-week run fit the retry budget and the Free Edition quota; latency measured | NOT RUN |
| C1 | Confluent Cloud: topic and schema created by an administrator, key with the listed rights, adapter publishes both | NOT RUN |

## Local results

Run on 2026-12-23 on macOS with Docker, registry on port 18081 (8081 was taken), the adapter as `java -jar` (JDK 27),
the stand-in and demo on Python 3.11. All against the stand-in: none of this says anything about the champion model.

| Check (quickstart) | Result |
| --- | --- |
| A: `ruff check .`, `sqlfluff lint src` | pass |
| A: `pytest --cov --cov-fail-under=80` | 1365 passed, 63 skipped, coverage 93% |
| A: `./gradlew :pos-adapter:test` (client module included), contract baseline taken from `HEAD` | pass |
| B3: one day with forecasts (`scripts/run_adapter_local.sh`) | 4112 lines, 4112 forecast events, 6 requests, all `not_enriched_*` 0; `printEvents` shows `forecast_source=standin` |
| B4: demo in a browser | 2026-11-24: point 31.8, range 19.0 to 44.4, stand-in warning, feature row; 2027-01-15: refusal, no number |
| C: 2026-10-01 | 3741 lines, `not_enriched_out_of_window` 3741, exit 0 |
| C: nothing listening at the URL | 4112 lines published, `not_enriched_unreachable` 4112, exit 1 after 177 s (15 requests) |
| C: `ADAPTER_ENRICH_FORECAST=yes` | exit 2, nothing published |
| C: forecast topic missing; wrong URL path (404) | exit 2, nothing published |
| C: switch unset | 4112 line events, the F11 summary fields only, forecast topic unchanged |
| C: SIGINT and SIGTERM while waiting for the endpoint (at preflight) | ended in 0.4 s and 1 s, `interrupted`, exit 0 |
| C: default week off and on (SC-004) | 667 ms and 1113 ms in the run summary (1.3 s and 2.1 s with the JVM start): within twice; 32071 events each, 36 requests |

NOT RUN locally: a stop while lines were already being published with enrichment on (covered by unit tests only), and the
15-minute walkthrough timing of SC-003 by a person new to it.
