# Quickstart: validating the extensions

Commands and names: [contracts/](./contracts/). Nothing here has been run; record results in [gates.md](./gates.md).

## Automated (no account, broker or network)

```bash
pytest tests/observability
./gradlew :pos-adapter:test
ruff check .
```

## Local path (acceptance; Docker only, no account)

Prerequisites: those of `observability/local/README.md`, with the F11 stack and `make f12-local` running.

For SC-001 (L10), note the time when you open the README section and again when you see the first trace: at most 15
minutes, image and jar downloads included.

1. `make f13b-up OBSERVABILITY_EXT=local`
2. `OBSERVABILITY_EXT=local make f13-backfill`
3. In Grafana (`http://localhost:3000`, dashboard of signals): the run summary is visible within 15 s and is still
   there after the adapter exits (L4); the recent traces table has rows; a row opens a waterfall with `sales.publish`
   and `sales.send`; the distribution panel is filled (L2, L3).
4. Compare the run summary (published count, exit code) with a run with `OBSERVABILITY_EXT=none`: equal (L5).
5. `docker stop` the Tempo container, repeat step 2: same count and exit code, one exporter warning (L6).
6. `make f13b-up OBSERVABILITY_EXT=none`: no alloy, loki or tempo container; only the F13 dashboard (L7).

## Hosted path offline (no account; nothing is sent to Datadog)

1. With the F11 stack up: `OBSERVABILITY_EXT=datadog DD_WRITER_TYPE=LoggingWriter make f13-backfill`: the output shows
   `sales.publish` and `sales.send` and no other span (L8).
2. `make f13b-agent-drill`: both publish totals in the check's output, the sample log lines and one trace at the
   stand-in (L9).

## Hosted path (NOT RUN: needs a paid Datadog account)

Set `DD_API_KEY`, `DD_APP_KEY`, `DD_SITE` in `observability/local/.env`.

1. `make f13b-up OBSERVABILITY_EXT=datadog`, `OBSERVABILITY_EXT=datadog make f13-backfill`: metrics, logs and two-span
   traces appear (D1).
2. `make datadog-apply` twice: one dashboard, one monitor (D3).
3. `OBSERVABILITY_EXT=datadog make f13-alert-demo`: the monitor alerts before the 6 minutes end and resolves after the
   restart (D4).
4. `make f13b-down`.

Offline check that needs no account: with `DD_API_KEY` empty, step 1 exits 2 and names it.

## Workspace export (NOT RUN: needs a workspace and an account)

Create the secret, `databricks bundle deploy --profile <name>`, run `retail_metrics_export` once (W1). Without the
secret the run succeeds and sends nothing (W2). Never use the `DEFAULT` profile.
