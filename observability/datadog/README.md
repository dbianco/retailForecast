# The `datadog` extension (F13b)

**Nothing here has been run against Datadog or a Databricks workspace.** What was checked offline: the adapter's two
spans with `dd-java-agent`, and the Agent's configuration against a local stand-in. See
`specs/019-observability-extensions/gates.md`.

## Needs

A paid Datadog account, an API key, and for `make datadog-apply` an application key. Put `DD_API_KEY`, `DD_APP_KEY` and
`DD_SITE` (default `datadoghq.com`) in `observability/local/.env`. They are read from that file only, never from your
shell. An unknown site is refused, so that a typo cannot send a key elsewhere. It may cost money while the Agent runs.

## Run it (NOT RUN)

```bash
make f13b-up OBSERVABILITY_EXT=datadog            # exits 2 without DD_API_KEY
OBSERVABILITY_EXT=datadog make f13-backfill
make datadog-apply                                # dashboard "Retail stream (F13b)" and the monitor
OBSERVABILITY_EXT=datadog make f13-alert-demo     # the monitor mirrors the local alert
make f13b-down
```

`datadog-apply` matches the dashboard by title and the monitor by name and the tag `managed_by:retail-f13b`, creates or
updates them, deletes nothing, and changes nothing when two match. The monitor notifies nobody until you add a
recipient.

"Published per minute" is the change of the running total between one-minute buckets: it stays empty for a run shorter
than a minute (`make f13-backfill` is about that long) and never counts a run's first minute. Read the two totals for
what a run sent. What leaves the machine is listed in [`../local/README.md`](../local/README.md#what-datadog-sends-off-the-machine).

## Check without an account

The Agent, with the committed configuration and a placeholder key, against a stand-in on a network with no route out:

```bash
make f13b-agent-drill
```

It shows that the Agent loads the configuration, collects both totals as gauges, and forwards the log lines and one
trace. It cannot show that Datadog accepts or displays them, or that the dashboard and monitor queries match.

The adapter's spans, printed by the tracer and sent nowhere (needs the F11 stack only):

```bash
OBSERVABILITY_EXT=datadog DD_WRITER_TYPE=LoggingWriter ADAPTER_FROM_DATE=2026-11-30 ADAPTER_TO_DATE=2026-11-30 \
  ADAPTER_RATE_EVENTS_PER_SEC=100 scripts/run_adapter_local.sh
```

## Workspace export (NOT RUN)

`src/11_metrics_export.py` is run by the job `retail_metrics_export` (paused; every 15 minutes when unpaused), apart from
`retail_daily`. It sends `retail.jobs.export_heartbeat`, `.last_run_success`, `.last_run_duration_seconds` (of the daily
job) and `.stream_offset_age_seconds` (from `v_sales_stream_status`, absent when the view is missing or empty). The key
comes from secret scope `retail_observability`, key `dd_api_key`; without it the run succeeds and sends nothing. Change
the site with the job parameter `dd_site`. Free Edition may not be able to reach Datadog.
