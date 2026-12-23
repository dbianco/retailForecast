# Point-of-sale adapter

A Spring Boot command-line service that replays the committed `data/sales/*.csv` as synthetic basket lines and publishes
them as Avro events to `retail.sales.line.v1`. The contract is in [`contracts/events/`](../../contracts/events/). It
reads nothing else and generates no sales data of its own.

The local Docker stack is the primary path. Publishing to Confluent Cloud is switched on by configuration and **has not
been run against a cloud cluster yet** (see [gates](../../specs/011-pos-adapter-kafka/gates.md)).

## Prerequisites

Docker (with Compose) and a JDK 21 or newer (tried on 27). Run every command from the repository root. The first run
downloads Gradle, the dependencies and two images.

## Run

```bash
docker compose -f docker-compose.kafka.yml up -d --wait
./gradlew :pos-adapter:bootRun
```

The run ends with a `Run summary` log line: events published, rows skipped (no store, negative units), rows with zero
units, and the outcome. By default it replays 2026-11-24 to 2026-11-30.

**Port already in use** (8081 often is): pick others and tell the adapter.

```bash
export KAFKA_PORT=19092 SCHEMA_REGISTRY_PORT=18081
export KAFKA_BOOTSTRAP_SERVERS=localhost:19092 SCHEMA_REGISTRY_URL=http://localhost:18081
```

Stop the stack and delete its data with `docker compose -f docker-compose.kafka.yml down -v`.

## Consume

```bash
docker compose -f docker-compose.kafka.yml exec schema-registry kafka-avro-console-consumer \
  --bootstrap-server kafka:29092 --topic retail.sales.line.v1 --from-beginning --max-messages 5 \
  --property schema.registry.url=http://localhost:8081
```

- The addresses in that command are the ones inside the containers; port overrides do not change them.
- Plain `kafka-console-consumer` shows the encoded bytes. The Avro one decodes them, but still shows the two decimal
  fields (`unit_price`, `discount_pct`) as escaped bytes.
- To read them as numbers (local stack only): `./gradlew :pos-adapter:printEvents` (10 events; `--args 50` for more).

A line's net revenue is `qty × unit_price × (1 − discount_pct)`. Sum a day's lines before rounding, and allow one cent
per source row. `(basket_id, product_id)` identifies an event: a replay with the same seed repeats it, so keep one seed
per topic.

## Configuration

Environment variables, or `KEY=value` lines (no quotes) in `.env` at the repository root, which git ignores. Start from
[`.env.example`](../../.env.example). An empty value means "not set".

| Name | Default | Notes |
| --- | --- | --- |
| `ADAPTER_SEED` | 42 | basket grouping only |
| `ADAPTER_RATE_EVENTS_PER_SEC` | 0 (unlimited) | upper bound |
| `ADAPTER_FROM_DATE`, `ADAPTER_TO_DATE` | 2026-11-24, 2026-11-30 | inclusive; the data is 2025-01-01 to 2026-11-30 (about 2.5 million events) |
| `ADAPTER_DATA_DIR` | `data/sales` | |
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | |
| `KAFKA_TOPIC_SALES` | `retail.sales.line.v1` | |
| `SCHEMA_REGISTRY_URL` | `http://localhost:8081` | |
| `ADAPTER_METRICS_PORT` | 9404 | metrics endpoint (F13); 0 disables; a busy port only warns |
| `ADAPTER_METRICS_ADDRESS` | `127.0.0.1` | |
| `ADAPTER_METRICS_LINGER_SECONDS` | 0 | time the endpoint stays up after the run; a stop signal ends it |
| `KAFKA_API_KEY`, `KAFKA_API_SECRET` | none | cloud only, secret |
| `SCHEMA_REGISTRY_API_KEY`, `SCHEMA_REGISTRY_API_SECRET` | none | cloud only, secret |

**Mode.** Local when every bootstrap server is localhost and no key is set (plaintext, the adapter registers the schema).
Otherwise cloud: both URLs and all four secrets are required, the connection is SASL/PLAIN over TLS, the registry URL
must be `https`, and the adapter never registers a schema.

**Exit codes.** 0 done (also after SIGTERM with everything acknowledged), 1 broker, registry, delivery or data failure,
or events still unacknowledged at shutdown, 2 configuration or credentials.

**Optional telemetry (F13b).** With `OBSERVABILITY_EXT=local` or `datadog`, `bootRun` writes a structured log to
`tmp/observability/logs/adapter.log`, masks the configured secrets in every record, and attaches the OpenTelemetry or
Datadog Java agent (downloaded then, checked against a SHA-256 pinned in `build.gradle`; a mismatch stops the run before
publishing). The agents instrument nothing by themselves: the adapter creates two spans, `sales.publish` (until the
broker answers) and its child `sales.send`, for the first publish and then at most one a second, 500 a run, with no key,
value or message text and no record headers. A normal end waits `TELEMETRY_DRAIN_SECONDS` (3, at most 5) for the last
spans; a stopped run does not wait. In `none` (default), or with `java -jar` or an IDE, none of this happens. See
[`observability/local/README.md`](../../observability/local/README.md).

**Metrics (F13).** While it runs, `GET /actuator/prometheus` serves `retail_adapter_events_published_total` and
`retail_adapter_events_failed_total`, and nothing else. It does not change what is published or the exit code. To watch
it on a dashboard: [`observability/local/README.md`](../../observability/local/README.md).

**Stopping.** On SIGTERM the adapter stops reading, delivers what the producer accepted and exits within 30 seconds. Send
the signal to the Java process (`java -jar adapters/pos-adapter/build/libs/pos-adapter.jar`, built with
`./gradlew :pos-adapter:bootJar`); a signal sent to Gradle does not reliably reach it.

## Forecast events (F14b)

With `ADAPTER_ENRICH_FORECAST=true` the adapter asks the forecast endpoint (F14) once per store, product and day, and
publishes one [`retail.sales.forecast.v1`](../../contracts/events/retail.sales.forecast.v1.md) event per sale line, keyed
by `basket_id`, beside the line event. The line events are the same with the switch on or off. Off (the default), nothing
below is read and nothing changes. Only the local path against the stand-in has run
([gates](../../specs/020-forecast-client/gates.md)); the walkthrough is in the
[repository README](../../README.md#forecasts-on-the-event-stream-f14b).

| Name | Default | Notes |
| --- | --- | --- |
| `ADAPTER_ENRICH_FORECAST` | `false` | `true` or `false`; anything else exits 2 |
| `KAFKA_TOPIC_FORECAST` | `retail.sales.forecast.v1` | must differ from the sales topic |
| `FORECAST_ENDPOINT_URL` | none | the full invocations URL; `https`, or `http` for this machine |
| `FORECAST_ENDPOINT_TOKEN` | none | secret; required unless the host is this machine |

**The numbers** are the forecast of a product in a store for a whole day, repeated on every matching line: never sum them
over events. `forecast_source` is `standin` for an endpoint on this machine and `endpoint` for any other.

**Limits.** Answers and refusals are cached in memory for 24 hours, so a redeploy during a run is not noticed. Delivery is
best effort: not atomic with the line topic, and a replay repeats events. Temporary failures are retried for up to 180
seconds; after one lookup ends without an answer, the rest of the run is published without forecasts (rerun the range).

**Summary and exit codes.** The `Run summary` line also has `forecast_requests`, `forecast_events_published`,
`forecast_events_failed` and `not_enriched_out_of_window`, `_no_features`, `_unreachable`, `_auth`, `_rejected`.

| Situation | Code | Lines published |
| --- | --- | --- |
| all enriched, or only days outside the served window | 0 | all |
| bad setting; forecast topic or subject missing; HTTP 401, 403 or 404 at the start | 2 | none |
| a key without features, endpoint unreachable, token or request rejected, forecast events failed | 1 | all |

When the line run itself fails, its code wins.

`./gradlew :pos-adapter:printEvents --args='10 retail.sales.forecast.v1'` prints the second topic (local stack only).

## Change the contract

The policy is `BACKWARD`: a new optional field (with a default) is allowed; a new required field, or any change of a
logical type, precision or scale, is not. A really breaking change is a new `retail.sales.line.v2.avsc` and topic.

CI compares the contract with the base branch and checks the JSON Schema copy
(`retail.sales.line.v1.schema.json`), so change both. To run the comparison locally:

```bash
mkdir -p build/contract-baseline
git show main:contracts/events/retail.sales.line.v1.avsc > build/contract-baseline/retail.sales.line.v1.avsc
touch build/contract-baseline/extracted.ok
CONTRACT_BASELINE_DIR=build/contract-baseline ./gradlew :pos-adapter:test
```

The registry does not reject a change of decimal precision or scale; only the test does.

### Registry check by hand

Against the local registry, after the adapter has run once (it registers the schema). Needs `jq`.

```bash
REGISTRY=${SCHEMA_REGISTRY_URL:-http://localhost:8081}
AVSC=contracts/events/retail.sales.line.v1.avsc
SUBJECT=retail.sales.line.v1-value
submit() {
  jq -c --argjson field "$1" '.fields += [$field] | {schema: tojson}' "$AVSC" |
    curl -s -w ' HTTP %{http_code}\n' -H 'Content-Type: application/vnd.schemaregistry.v1+json' \
      -d @- "$REGISTRY/subjects/$SUBJECT/versions"
}
submit '{"name":"channel","type":"string"}'                          # rejected: HTTP 409, no default
submit '{"name":"channel","type":["null","string"],"default":null}'  # accepted: HTTP 200, a new version
```

The accepted version stays in the local registry; `down -v` removes it. In Confluent Cloud an administrator runs the same
two calls with `-u "$KEY:$SECRET"` on a scratch subject set to `BACKWARD`, never on the live one.

## Confluent Cloud

Confluent Cloud is not free without conditions: creating resources needs a payment method, the trial ends after 30 days
(the organization is then suspended unless a payment method is on file) and charges are possible.

### Provisioning (an administrator, once)

The adapter creates nothing in the cloud. These commands use the `confluent` CLI with the administrator's own login.
They follow the CLI reference but **have not been run**; correct them on first use.

```bash
confluent login
confluent environment create retail --governance-package essentials   # note the env-... id
confluent environment use <env-id>
confluent kafka cluster create retail --cloud aws --region us-east-2 --type basic   # note the lkc-... id
confluent kafka cluster use <lkc-id>
confluent kafka topic create retail.sales.line.v1 --partitions 6 \
  --config message.timestamp.type=LogAppendTime      # broker receive time, so the stream ingest (F12) can report real lag
confluent schema-registry cluster describe                             # note the lsrc-... id and the endpoint URL
```

Schema commands need a registry key of the administrator (`confluent api-key create --resource <lsrc-id>`):

```bash
confluent schema-registry schema create --subject retail.sales.line.v1-value \
  --schema contracts/events/retail.sales.line.v1.avsc --type avro
confluent schema-registry subject update retail.sales.line.v1-value --compatibility backward
```

The adapter's principal, with write access to one topic and read access to one subject:

```bash
confluent iam service-account create pos-adapter --description "Point-of-sale adapter"   # note the sa-... id
confluent kafka acl create --allow --service-account <sa-id> --operations write --topic retail.sales.line.v1
confluent iam rbac role-binding create --principal User:<sa-id> --role DeveloperRead \
  --resource Subject:retail.sales.line.v1-value --environment <env-id> --schema-registry-cluster <lsrc-id>
confluent api-key create --resource <lkc-id> --service-account <sa-id>
confluent api-key create --resource <lsrc-id> --service-account <sa-id>
```

Put the two key pairs, the bootstrap server and the registry URL in `.env`.

Two points are still unconfirmed and are settled on first use:

- **`DeveloperRead` on one subject under Essentials.** If it is not available, use the narrowest read-only registry role
  offered, record it in the gates file as a deviation and get the owner's approval first. Never grant registry write or
  admin. With no acceptable read-only role, do not publish to the cloud.
- **Topic `WRITE` alone for an idempotent producer.** If publishing is refused for the cluster, add only
  `confluent kafka acl create --allow --service-account <sa-id> --operations idempotent-write --cluster-scope` and record it.

### Forecast events (not run)

Only for `ADAPTER_ENRICH_FORECAST=true`. The administrator creates the second topic, registers its schema and gives the
adapter's keys two more rights: write on that topic and read on its subject.

```bash
confluent kafka topic create retail.sales.forecast.v1 --partitions 6
confluent schema-registry schema create --subject retail.sales.forecast.v1-value \
  --schema contracts/events/retail.sales.forecast.v1.avsc --type avro
confluent schema-registry subject update retail.sales.forecast.v1-value --compatibility backward
confluent kafka acl create --allow --service-account <sa-id> --operations write --topic retail.sales.forecast.v1
confluent iam rbac role-binding create --principal User:<sa-id> --role DeveloperRead \
  --resource Subject:retail.sales.forecast.v1-value --environment <env-id> --schema-registry-cluster <lsrc-id>
```

A later schema version: merge it to `main` (CI checks it), then the administrator registers it.

## Tests

```bash
./gradlew :pos-adapter:test
```

JVM unit tests only: no broker, registry or credentials.
