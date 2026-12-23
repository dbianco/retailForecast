# Contract: hosted path and workspace export

## Services of `compose.ext-datadog.yml`

| Service | Published | Gets | Sends |
| --- | --- | --- | --- |
| `datadog-agent` | `127.0.0.1:${DD_APM_PORT}` | `DD_API_KEY`, `DD_SITE`, `ADAPTER_METRICS_PORT` (default 9404), the log folder (read only) | traces, log file, OpenMetrics scrape of the adapter every 5 s |
| `dd-publisher` | none | `DD_API_KEY`, `DD_SITE`, `KAFKA_DOCKER_PORT`, `KAFKA_TOPIC_SALES`, `STREAM_DIR_HOST` mounted at `/stream` (read only) | the two lag gauges every 15 s |

No observer principal, warehouse or Confluent setting reaches either. Images are pinned; `DD_SITE` must be a documented
site (checked by `ext.py`, the publisher, apply and the export; else exit 2 and nothing is sent); traffic to Datadog is
HTTPS. A refused key or an unreachable site is logged when the state changes, not per sample.

## Offline drill: `make f13b-agent-drill`

`drill/compose.drill.yml` over the hosted override. Starts only `datadog-agent` and a stand-in, on an `internal` network
(no route out), with a placeholder key that replaces any real one. The stand-in serves sample counters as
`host.docker.internal`, receives metrics, logs and traces, and posts one sample trace to the Agent. Exit 0 when both
totals are collected and the logs and the trace arrive, else 1. Stops its containers at the end. Not run (L9).

## `make datadog-apply`

1. Read `DD_API_KEY`, `DD_APP_KEY`, `DD_SITE` from `observability/local/.env`; a missing one or an unknown site: exit 2.
2. Look up the dashboard by exact title and the monitor by exact name and tag.
3. More than one match of either: exit 1, nothing changed.
4. Create or update. Any HTTP error: exit 1 with the status code and the object name, no key, no request headers.

It never deletes and never touches another object. Running it twice leaves one of each. If the second call fails after
the first changed something, running it again completes it.

## Workspace job `retail_metrics_export` (not run)

| Item | Value |
| --- | --- |
| Definition | `databricks.yml`, its own job, schedule paused; no task of `retail_daily` depends on it |
| Notebook | `src/11_metrics_export.py`; parameters `catalog`, `schema`, `dd_site`, `daily_job_id` |
| Secret | scope `retail_observability`, key `dd_api_key` |
| Not configured | prints "not configured", succeeds, sends nothing |
| Unknown `dd_site` | the job fails before anything is sent |
| Send fails or is blocked | this job fails after a 30 s request timeout; no other job is affected |
| Metrics | see [data-model.md](../data-model.md) |
