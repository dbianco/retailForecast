# Contract: adapter configuration and behaviour

Environment variables, or `KEY=value` lines in the root `.env`.

| Name | Default | Notes |
| --- | --- | --- |
| `ADAPTER_SEED` | 42 | basket grouping only |
| `ADAPTER_RATE_EVENTS_PER_SEC` | 0 (unlimited) | |
| `ADAPTER_FROM_DATE`, `ADAPTER_TO_DATE` | 2026-11-24, 2026-11-30 | inclusive, ISO |
| `ADAPTER_DATA_DIR` | `data/sales` | relative to the repository root |
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | |
| `KAFKA_TOPIC_SALES` | `retail.sales.line.v1` | |
| `SCHEMA_REGISTRY_URL` | `http://localhost:8081` | |
| `KAFKA_API_KEY`, `KAFKA_API_SECRET` | none | cloud only, secret |
| `SCHEMA_REGISTRY_API_KEY`, `SCHEMA_REGISTRY_API_SECRET` | none | cloud only, secret |

**Mode**: local when the bootstrap server is localhost and no key is set (plaintext, schema auto-registration on).
Otherwise cloud: all four secrets and both URLs are required, `SASL_SSL` with `PLAIN`, `https` registry, auto-registration
off. A missing value exits 2 and names the variable, never its value.

**Range**: reversed, or entirely outside the data (2025-01-01 to 2026-11-30): exit 2. Valid with no rows: 0 events, exit 0.

**Exit codes**: 0 done (also after SIGTERM with everything acknowledged), 1 publish or broker failure or unacknowledged
events at shutdown, 2 configuration or credentials.

**Output**: JSON log lines; the last one is the run summary ([data model](../data-model.md)).
