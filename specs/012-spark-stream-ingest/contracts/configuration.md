# Contract: configuration

## Local (environment or the ignored root `.env`, names shared with F11)

| Name | Default |
| --- | --- |
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KAFKA_TOPIC_SALES` | `retail.sales.line.v1` |
| `SCHEMA_REGISTRY_URL` | `http://localhost:8081` |
| `KAFKA_API_KEY`, `KAFKA_API_SECRET` | none |
| `SCHEMA_REGISTRY_API_KEY`, `SCHEMA_REGISTRY_API_SECRET` | none |
| `STREAM_DIR` | `tmp/stream` |

Mode, as in F11: plaintext when the bootstrap server is localhost and no key is set; otherwise all four secrets and both
URLs are required, `SASL_SSL` with `PLAIN`, `https` registry. Both modes and both paths read with
`startingOffsets=earliest` and `failOnDataLoss=true`. Exit codes: 0 stopped by signal, 1 stream or data failure,
2 configuration or credentials. A missing value is named, never printed.

## Workspace

Secret scope `retail_stream`, keys `kafka_bootstrap_servers`, `kafka_api_key`, `kafka_api_secret`,
`schema_registry_url`, `schema_registry_api_key`, `schema_registry_api_secret`. Read only with `dbutils.secrets.get`.
Always the authenticated mode; the JAAS class uses the `kafkashaded.` prefix.

Bundle variables of `stream/databricks.yml`: `catalog` (`workspace`), `schema` (`retail_demo`),
`stream_service_principal` (application id, no default). CI validates with the placeholder
`00000000-0000-0000-0000-000000000000`, never deployed.

## Confluent Cloud (administrator, once)

1. Topic setting `message.timestamp.type=LogAppendTime` on `retail.sales.line.v1`.
2. Service account `retail-stream-ingest`: `READ` and `DESCRIBE` on the topic, `READ` on consumer groups with the prefix
   `spark-kafka-`, `DeveloperRead` on the subject `retail.sales.line.v1-value`.

Not run; the prefix and roles are to be checked on the first real run.
