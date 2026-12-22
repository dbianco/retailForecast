# Implementation Plan: Observability Core

**Branch**: `feature/F13-observability-core` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

**Note**: `.specify/` has no scripts, templates or constitution; the structure follows the F12 plan.

## Summary

A compose project in `observability/local/` runs Prometheus, Grafana, Alertmanager, a mock webhook receiver and a lag
exporter. The F11 adapter gains a small metrics endpoint. The exporter calls F12's `measure_lag` and, with workspace
credentials, reads a new chain-wide reconciliation view. One rule on offset age alerts, and `make f13-alert-demo` drives
it by stopping the consumer. Only the local path is accepted; the workspace path ships NOT RUN. Decisions:
[research.md](./research.md).

## Technical Context

**Language/Version**: Java 21 (adapter), Python 3.11+ (exporter, receiver, demo), SQL (Databricks dialect), YAML/JSON

**Primary Dependencies**: `micrometer-registry-prometheus` (version from the Spring Boot BOM), `prometheus-client`,
`confluent-kafka` 2.16.2, `databricks-sdk`; Prometheus, Grafana and Alertmanager images (tags pinned at T001)

**Storage**: Prometheus and Grafana named volumes; no new tables, one new view and one internal view

**Testing**: pytest with fakes and DuckDB (CI), JUnit for the adapter endpoint (CI), `promtool test rules` and the
[quickstart](./quickstart.md) (manual)

**Target Platform**: developer laptop with Docker Desktop; Linux needs the bind-address overrides (research R4)

**Project Type**: local observability stack beside a data pipeline

**Performance Goals**: notification 5 to 6 minutes after the last ingested record (SC-002)

**Constraints**: ports on `127.0.0.1`; no secrets in files, metrics or logs; adapter output, exit codes and shutdown
unchanged; stack starts without a workspace; Free Edition warehouse quota

**Scale/Scope**: one laptop, a handful of series, default retention

## Constitution Check

No constitution exists, so the gates come from `CLAUDE.md` and `docs/plan.md`.

| Gate | Before research | After design |
| --- | --- | --- |
| Code, comments, logs and test names in English | pass | pass |
| Batch tables, forecast, `data/` and `retail_daily` unchanged | pass | pass |
| Every per-store table filtered or not granted to region groups (F7) | at risk | pass (new internal view granted to no one) |
| Track B: smoke test is T001 | required | pass, with a deviation: `docs/plan.md` asks for it before any code, but the endpoint must exist to be scraped, so T001 is a thin slice that is kept |
| Track B: committed local-runnable demo | required | pass (`make f13-alert-demo`) |
| Free Edition check | required | pass with findings (below) |

## Free Edition check

- The stack itself is local and needs no workspace.
- Workspace collection uses the one small warehouse. Lag is read every 60 s there, which keeps the warehouse running;
  reconciliation every 15 minutes. The README says to stop the stack after a demo.
- Whether a service principal with these grants and an OAuth secret can be created on Free Edition is **not verified**.

## Design

### Adapter metrics (FR-005, FR-006)

A JDK `HttpServer` serves a Micrometer `PrometheusMeterRegistry` at `/actuator/prometheus` and nothing else. No web
starter, no change to the Spring lifecycle or `ShutdownCoordinator`. A port that cannot be bound logs a warning and the
run goes on. Counters read `EventPublisher`'s existing totals and exist at 0 before publishing. After the run an optional
linger keeps the endpoint up; a stop signal ends it, and the exit code is the run's. Names and settings:
[metrics](./contracts/metrics.md), [configuration](./contracts/configuration.md).

### Exporter (FR-007 to FR-009)

`observability/local/exporters/lag_exporter.py` collects in two background threads (lag, reconciliation) and answers
scrapes from the last good result, so a slow warehouse never delays a scrape or the lag. Age is computed at scrape time
from the newest timestamp. A result expires (series absent) when it has not been renewed in time. F12 code is not
changed: the exporter passes its own `offsets` function to `measure_lag` to reach the broker from the container.

`docker-compose.kafka.yml` gains a listener advertised as `host.docker.internal` for this (research R3).

### Reconciliation view and access (FR-008, FR-016, D1)

In `src/01c_stream_reconciliation.sql` (the on-demand `stream_reconciliation` job that is NOT part of `retail_daily`) the marked comparison moves into an internal view `v_sales_comparison_all` (no filter, no grants — a deviation from CLAUDE.md "every table with per-store rows has a filter", recorded as warning 11 below with a test enforcing "no file grants v_sales_comparison_all"). `v_sales_batch_vs_stream` selects from it with the same region join, filter, columns and grant as F12 shipped — the rows, columns, filter and grant of `v_sales_batch_vs_stream` are unchanged; only the source query becomes "select from the internal view instead of inlining the comparison" (research.md R7, deviation from spec D1 wording "untouched" — recorded in "Spec review warnings" below).

`v_stream_reconciliation_health` aggregates `v_sales_comparison_all` per `sale_date` ([data model](./data-model.md)) and is **created and granted in `src/01c_stream_reconciliation.sql`** (the same on-demand job, right after `v_sales_comparison_all`). It is NOT in `src/05c_apply_access.sql` because `05c` runs as the `apply_access` task of `retail_daily`, which must succeed even on a workspace that never ran the stream pipeline — putting the health view there would make `apply_access` fail when the stream views do not yet exist. The grants on `v_sales_stream_status` (widened from F12's `retail-hq`-only to the seven retail groups per FR-013) live in the same `01c` file next to the view create, since they depend on the view existing.

This **widens** F12's existing `retail-hq`-only grant on `v_sales_stream_status`: the F13 task list explicitly names `src/01c_stream_reconciliation.sql` as the file that records the new grants, and updates `tests/test_stream_ingest_sql.py` (currently asserts retail-hq-only at lines 180-183 — must be amended to assert the seven retail groups for both `v_sales_stream_status` and `v_stream_reconciliation_health`).

Both views are **outside** F7's parsed access-matrix table. `tests/test_access_control_sql.py` parses the main table in `specs/008-region-row-filters/contracts/access-matrix.md` and asserts that `src/05c_apply_access.sql` grants exactly those rows — adding entries there would make CI fail because the grants live in `01c`, not `05c`. Instead, `access-matrix.md` grows a new section after the main table: **"On-demand stream views (F13)"**, a short prose paragraph naming the two views, their classification (chain-wide, FR-013) and the file that grants them (`src/01c_stream_reconciliation.sql`). This section is NOT parsed by the CI test; the documentation task updates `README.md` (currently says "`v_sales_stream_status` (HQ)") to point at it.

The observer principal's grants are a separate on-demand file, `src/01d_stream_observer_grants.sql`, so F12's job needs no new parameter. The observer principal `retail-stream-observer` is created manually by a workspace admin (not by the pipeline); the steps are documented in `specs/013-observability-core/quickstart.md` under "Workspace setup — create the observer principal". `01d` is run as a one-shot notebook (not scheduled in `retail_daily`): the service principal's **application id** is passed in as a bundle variable `observer_principal_id` declared in `stream/databricks.yml`, **with a default empty string `""`** so `databricks bundle validate` still passes without the caller supplying a value (today's CI runs validate without providing F13 vars). The new one-shot job `grant_observer` in the same bundle guards on the variable: its first statement is `SELECT assert_true(:observer_principal_id != '', 'observer_principal_id must be set before running grant_observer')`, so a deploy that forgets to set the variable fails loudly at run time, not quietly.

Databricks SQL does NOT accept a parameter marker as the principal of a `GRANT ... TO` statement. `EXECUTE IMMEDIATE` also runs **one** statement per call, not a batch. `01d` therefore mirrors the parameter-marker pattern already used by `src/01c_stream_reconciliation.sql` (same bundle, same job runtime): parameter markers `:catalog`, `:schema` and `:observer_principal_id`, read through session variables, interpolated into each GRANT by **string concatenation with backtick quoting** (Databricks SQL `EXECUTE IMMEDIATE` accepts a `VARCHAR` built from `||`; `IDENTIFIER()` is used only for the top-of-file `USE CATALOG` / `USE SCHEMA` calls because `GRANT`'s object qualifier does not accept it inside an `EXECUTE IMMEDIATE` literal), and one statement per `EXECUTE IMMEDIATE`:

```
-- Fail loudly before granting anything if the variable was forgotten.
SELECT assert_true(:observer_principal_id != '',
                   'observer_principal_id must be set before running grant_observer');

USE CATALOG IDENTIFIER(:catalog);
USE SCHEMA IDENTIFIER(:schema);

DECLARE OR REPLACE VARIABLE sp STRING;
DECLARE OR REPLACE VARIABLE cat STRING;
DECLARE OR REPLACE VARIABLE sch STRING;
SET VAR sp = :observer_principal_id;
SET VAR cat = :catalog;
SET VAR sch = :schema;

EXECUTE IMMEDIATE 'GRANT USE CATALOG ON CATALOG `' || cat || '` TO `' || sp || '`';
EXECUTE IMMEDIATE 'GRANT USE SCHEMA ON SCHEMA `' || cat || '`.`' || sch || '` TO `' || sp || '`';
EXECUTE IMMEDIATE 'GRANT SELECT ON `' || cat || '`.`' || sch || '`.v_stream_reconciliation_health TO `' || sp || '`';
EXECUTE IMMEDIATE 'GRANT SELECT ON `' || cat || '`.`' || sch || '`.v_sales_stream_status TO `' || sp || '`';
```

The `grant_observer` job passes `observer_principal_id`, `catalog` and `schema` as job `base_parameters` so `:catalog`, `:schema` and `:observer_principal_id` are bound by Databricks at task execution time — the same mechanism F12's `stream_reconciliation` job already uses for `01c` (`USE CATALOG IDENTIFIER(:catalog)`). No `${...}` bundle substitution is used inside the SQL text, because `${catalog}` and `${schema}` are a DLT pipeline SQL feature, not a job-notebook feature, and would fail silently or literally in `01d`.

A CI test `test_01d_grants_one_execute_immediate_per_statement_and_uses_parameters` reads `src/01d_stream_observer_grants.sql` and asserts: (a) at least 4 separate `EXECUTE IMMEDIATE` statements exist (one per GRANT), (b) each one reads `cat`, `sch` and `sp` session variables (never hard-coded `workspace` / `retail_demo` / an app id), (c) the file uses `:catalog`, `:schema`, `:observer_principal_id` as parameter markers (not `${...}`), (d) no GRANT statement outside the EXECUTE IMMEDIATE blocks appears, (e) the file begins with the `SELECT assert_true(:observer_principal_id != '', ...)` guard BEFORE any USE / DECLARE / GRANT statement, so a missing variable fails loudly before any grant can run. The grants file is idempotent (every statement is `GRANT` which is a no-op on re-run) and can be re-run if the principal is re-created.

See `contracts/configuration.md` for how the sidecar discovers the observer principal's OAuth token: the sidecar reads `DATABRICKS_HOST` + `DATABRICKS_CLIENT_ID` + `DATABRICKS_CLIENT_SECRET` env vars (OAuth client credentials of the observer principal — no user PAT). The old `DATABRICKS_TOKEN` env var is NOT accepted on the workspace path: a PAT belongs to a human user, not the observer principal, and would violate FR-016. The exporter and `alert_demo.py` both read a single env var `LAG_SOURCE` (`local` or `workspace`) to select their source; the F13 Makefile targets `make f13-alert-demo` and `make f13-backfill` set `LAG_SOURCE` so the exporter and the script always agree on which side is being driven.

The observer is a member of `account users` like every identity, so its negative check is "a filtered view returns no rows", not "no grant".

### Stack, dashboard, alert (FR-001 to FR-004, FR-010 to FR-012)

All configuration is committed and provisioned. Grafana allows anonymous viewing (loopback only); the admin password
comes from `.env`. Scrape and evaluation every 5 s, no `for`, `group_wait` 0 s. The receiver checks basic auth and logs
one JSON line per alert. See [alert](./contracts/alert.md).

The dashboard has the two main panels plus three supporting cross-check panels: records waiting, reconciliation and collection status. Collection status matters because an exporter failure makes the age absent, which resolves a firing alert (FR-011); the panel is a deliberate addition beyond FR-010's named cross-checks (records waiting + reconciliation) and is recorded in "Spec review warnings" below.

### Demo (FR-013, FR-014)

Two code paths, selected by the make variable `LAG_SOURCE` (passed on the command line as `LAG_SOURCE=local` or `LAG_SOURCE=workspace`; default `local`). The same variable drives the exporter and the demo so they always agree on which side is being driven.

Because the exporter runs as a long-lived compose container that read `LAG_SOURCE` from `observability/local/.env` when it was created, exporting a different value from a make target would NOT change the running container. The demo targets handle this in two steps, using signals that already exist (no new HTTP routes on the exporter):

1. **Check**: `make f13-alert-demo LAG_SOURCE=<X>` queries Prometheus with `curl -s 'http://127.0.0.1:${PROMETHEUS_PORT}/api/v1/query?query=retail_lag_collect_success'` and reads the `source` label from the sample. `retail_lag_collect_success` (defined in `contracts/metrics.md`) is the right series for this check because it is produced on every collection cycle regardless of whether an age value is available (FR-009: the age itself can be absent when nothing has been ingested, but the success/failure gauge is always emitted). The metric carries a `source="local"|"workspace"` label, so the running configuration is visible to anyone who can reach Prometheus — no new exporter endpoint and no warm-up publish needed. If the sample's `source` disagrees with the requested `LAG_SOURCE`, the demo exits non-zero and tells the operator to run `make f13-restart-exporter LAG_SOURCE=<X>`. If no sample exists yet (fresh exporter, no scrape round), the demo waits one scrape interval (default 5 s) + 2 s and retries once before erroring out with "exporter has not produced a sample yet; check `docker logs retail-lag-exporter`".
2. **Recreate**: `make f13-restart-exporter LAG_SOURCE=<X>` writes `LAG_SOURCE=<X>` into `observability/local/.env` (one line change, nothing else touched), then runs `docker compose up -d --force-recreate lag-exporter`. The six cloud credentials in `observability/local/.env` are NEVER deleted by this step: Confluent Cloud shows an API secret only once, so the credentials stay as the operator entered them and `LAG_SOURCE=workspace` later works without re-entry.

The branching lives in **the exporter's wrapper around `measure_lag`**, not in a destructive `.env` edit. F12's `measure_lag` in `src/stream_lag_lib.py` is unchanged: it takes a `source` argument and an optional injectable `offsets` function (research R5). F12's `settings_from_env` on `local` only accepts plaintext for brokers in `_LOCAL_HOSTS` (`localhost`, `127.0.0.1`, `[::1]`); `host.docker.internal` is NOT in that list, so the exporter must NOT pass `KAFKA_BOOTSTRAP_SERVERS=host.docker.internal:...` into `measure_lag`'s env or it raises `ConfigurationError` every cycle.

The F13 exporter therefore follows research R5 literally:

- On `LAG_SOURCE=local`, the exporter builds a fresh env dict for `measure_lag` that **omits `KAFKA_BOOTSTRAP_SERVERS` entirely** (not injected, not overridden) and also strips the other five cloud-credential keys (`KAFKA_API_KEY`, `KAFKA_API_SECRET`, `SCHEMA_REGISTRY_URL`, `SCHEMA_REGISTRY_API_KEY`, `SCHEMA_REGISTRY_API_SECRET`). The broker address `host.docker.internal:${KAFKA_DOCKER_PORT}` (R3/R5) is used **only inside the `offsets` function** the exporter passes to `measure_lag` — that function replaces the bootstrap server with `dataclasses.replace(settings, bootstrap_servers=...)` and calls F12's `broker_offsets` (research R5; no second offset reader), after `settings_from_env` has accepted the local defaults. The operator's `.env` and shell environment are untouched — only the local dict passed to `measure_lag` is filtered.
- On `LAG_SOURCE=workspace`, the exporter passes the six credential keys through to `measure_lag` as-is and the stock F12 Confluent Cloud path runs.

A new test `test_exporter_sanitises_env_and_injects_offsets_for_local` asserts: (a) with cloud credentials present in the process env, a `local` collect call reaches `measure_lag` with an env dict that excludes all six cloud keys (including `KAFKA_BOOTSTRAP_SERVERS`); (b) the exporter supplies an `offsets` function that reads through `host.docker.internal:${KAFKA_DOCKER_PORT}`, so the local-host whitelist in `settings_from_env` never sees that address; (c) a `workspace` collect call passes all six keys through unchanged and does not override `offsets`.

The workspace path's "polling ... through the sidecar" also goes through Prometheus using the same `curl` + label pattern — no direct access to the exporter container from the host script.

**Local path** (`LAG_SOURCE=local`): `observability/local/alert_demo.py`, called by `make f13-alert-demo LAG_SOURCE=local` (default). Check the consumer and the stack; publish one day and wait until it is read; stop the local consumer with `pkill -f src/01b_stream_ingest.py`; publish again (unread); wait 6 minutes; publish a fresh batch; restart the consumer in the background with a log file; wait for the resolved state. An interruption prints the restart command.

**Workspace path** (`LAG_SOURCE=workspace`): same `alert_demo.py` script, different branches. Check that the Lakeflow pipeline `retail_stream_pipeline` is running and that Confluent Cloud credentials are present; publish one day to the cloud broker (F11 in Confluent Cloud mode) and wait on the exporter's offset-age series with `source="workspace"` in Prometheus until it is current (the script reads only Prometheus and needs no identity for the view); stop the pipeline with `make f12-stop-stream` (which runs `databricks pipelines stop <id>`); publish again to the cloud broker (unread by the stopped pipeline); wait 6 minutes; publish one more fresh batch; restart with `make f12-start-stream`; wait for the resolved state, polling the workspace exporter's offset-age metric through the sidecar. If any step cannot run because Confluent Cloud or the workspace is not reachable, the script prints "workspace path not available in this environment" and exits non-zero with a clear message; tasks.md marks the workspace path ticks [X] NOT RUN with the standard gates.md deferral — and `gates.md` keeps the NOT RUN items in a dedicated "Unverified" section so a reader never mistakes a ticked NOT RUN task for a verified pass.

`make f13-backfill LAG_SOURCE=<local|workspace>` runs the short paced backfill with a linger against the matching Kafka target. The target is chosen by the make rule itself through standard Spring Boot environment-variable binding (not through a non-existent `--spring-config.override` flag), so a root `.env` that happens to point at Confluent Cloud does NOT leak into the local demo:

- For `LAG_SOURCE=local`, the Java POS adapter is invoked with these env overrides in its process environment, so a root `.env` set for Confluent Cloud does not leak in: `KAFKA_BOOTSTRAP_SERVERS=127.0.0.1:${KAFKA_PORT:-9092}` (the **host** listener from `docker-compose.kafka.yml`, NOT the container-only `DOCKER` listener on `KAFKA_DOCKER_PORT` which advertises `host.docker.internal:9094` and does not resolve on the host) and `SCHEMA_REGISTRY_URL=http://127.0.0.1:${SCHEMA_REGISTRY_PORT:-8081}`. The four cloud credential vars (`KAFKA_API_KEY`, `KAFKA_API_SECRET`, `SCHEMA_REGISTRY_API_KEY`, `SCHEMA_REGISTRY_API_SECRET`) are removed from the subprocess env via `env -u …`, and a new `scripts/run_adapter_local.sh` wrapper (added by F13; listed in Project Structure and Modified below) runs the adapter with `ADAPTER_ENV_FILE` set to a copy of the root `.env` without the six cloud keys, written under `tmp/`, so the other settings there (`ADAPTER_*`, `KAFKA_TOPIC_SALES`) still apply; a variable set in the shell still wins. This mechanism is **Java-only**: `ADAPTER_ENV_FILE` is a Spring Boot setting and has no effect on the Python consumer.

- For the F12 Python consumer `src/01b_stream_ingest.py` restarted by the demo, `load_env()` in `src/stream_ingest_lib.py` always reads `ROOT/.env` and env vars only win when truthy. F12 code stays unchanged, so the plan cannot thread a filtered env file into the Python path. The honest mechanism is **a preflight that refuses to run when the root `.env` holds cloud settings**: before `alert_demo.py` stops anything, it reads `ROOT/.env` (using the same file-parsing logic F12's `load_env` uses, imported from `src.stream_ingest_lib.load_env` — NO `odoo.jsonlog` usage, that was a mistake in an earlier draft), and if any of the four cloud credential keys is present with a non-empty value OR `KAFKA_BOOTSTRAP_SERVERS` is set to a non-local address, it exits non-zero with: "root .env holds Confluent Cloud settings; `LAG_SOURCE=local` is not safe here. Either clear the cloud keys from .env (keep them in `observability/local/.env`), or run `make f13-alert-demo LAG_SOURCE=workspace`." The preflight runs before any `pkill` or `make f12-stop-stream`, so a cloud-configured `.env` is detected before anything is stopped. The committed `.env.example` shows a local-clean root `.env` so a new engineer never puts Confluent Cloud keys at the root; cloud keys belong in `observability/local/.env`, not at the root.

The demo also sets `STREAM_DIR` to the same value `STREAM_DIR_HOST` in `observability/local/.env` resolves to, so a custom `STREAM_DIR` does not leave the exporter reading an empty directory; `alert_demo.py` resolves both at startup and errors out with a clear message if they disagree.
- For `LAG_SOURCE=workspace`, the rule requires `KAFKA_BOOTSTRAP_SERVERS` + `KAFKA_API_KEY` + `KAFKA_API_SECRET` + `SCHEMA_REGISTRY_URL` + `SCHEMA_REGISTRY_API_KEY` + `SCHEMA_REGISTRY_API_SECRET` to be present in the shell environment (or via `observability/local/.env`); the make rule aborts with a clear error if any is empty, and otherwise passes them through unchanged.

If a mismatch between the running exporter and the requested backfill is detected via the Prometheus `source` label (same `retail_lag_collect_success` check as `make f13-alert-demo`), the target exits non-zero before starting the backfill.

## T001: smoke test (first task)

A thin slice, kept as the start of the implementation: the adapter endpoint, the Kafka listener, and Prometheus,
Alertmanager and the receiver.

| Part | Pass criterion | Status |
| --- | --- | --- |
| Scrape | Two scrapes within 30 s with a non-zero increase of the published counter | NOT RUN |
| Route | An `amtool` test alert reaches the receiver, which logs it | NOT RUN |
| Broker from a container | Watermark offsets are read through `host.docker.internal` | NOT RUN |
| Interval and threshold documented | `observability/local/README.md` is created in the T001 slice with three values that match `contracts/alert.md` and `contracts/metrics.md`: scrape interval 5 s, evaluation interval 5 s, threshold 300 s on offset age. (No `for` clause per `contracts/alert.md`.) A committed test `test_observability_local_readme_states_intervals` reads this file and asserts the three values are named verbatim. | NOT RUN |
| Workspace | Observer principal reads both views and no filtered rows | NOT RUN (needs a workspace) |

Results go to `gates.md`. If the container cannot reach the host, stop and report before building the rest. The `observability/local/README.md` file is written as part of the T001 slice (see "Implementation order" below) so the scrape interval and alert threshold are documented alongside the configuration that enforces them.

## Spec review warnings (specify-review.md)

| Warning | Resolution |
| --- | --- |
| 1. Tools named in the spec | Accepted; `docs/plan.md` fixes them. |
| 2. `docs/plan.md` differs from FR-008 and FR-016 | A task amends the F13 entry. |
| 3. "No grant" impossible with `account users` | Check "no rows". |
| 4. Who else is granted the views | Seven retail groups, plus the observer (D1; "FR-013" there is F7's). |
| 5. Health view undefined | Defined in the data model, built from the same comparison. |
| 6. Query interval against FR-009 | 60 s lag, 900 s reconciliation, expiry after two intervals (research R6). |
| 7. Absent age resolves the alert | Collection status panel and `retail_lag_collect_success`. |
| 8. Checklist says D1 unconfirmed | D1 is current; a task updates the checklist note. |
| 9. D1 says `v_sales_batch_vs_stream` "stays untouched" (plan review) | Rows, columns, filter and grant on `v_sales_batch_vs_stream` are unchanged; only its source query is re-pointed at the new internal view `v_sales_comparison_all`. Research R7 explains the mechanical change; no user-visible behaviour of `v_sales_batch_vs_stream` changes. A task amends D1's wording in spec.md to "unchanged in rows, columns, filter and grant". |
| 10. FR-010 names only two supporting panels; dashboard adds collection status (plan review) | Accepted deviation: the collection-status panel is a direct consequence of warning 7 (absent age resolves a firing alert). A task amends FR-010 in spec.md to name three supporting panels: records waiting, reconciliation, and collection status. |
| 11. `v_sales_comparison_all` has per-store rows with no row filter (plan review) | Accepted deviation from CLAUDE.md "every per-store table/view has a filter". The view is an internal staging artefact for `v_sales_batch_vs_stream` and `v_stream_reconciliation_health`; it is never granted. A CI test `test_v_sales_comparison_all_has_no_grants` scans `01c` + `05c` + any other SQL file and asserts the view name does not appear in any `GRANT` statement. Recorded here so a future reader understands the deviation. |
| 12. `tests/test_stream_ingest_sql.py` asserts `v_sales_stream_status` grants (plan review) | That file is in the Modified list and the grant assertions at lines 180-183 are amended: `v_sales_stream_status` and `v_stream_reconciliation_health` are both granted to the seven retail groups (chain-wide per FR-013). The retail-hq-only assertion is removed and replaced with the chain-wide assertion. In addition, the same file asserts that no GRANT in `01c` names `retail-region*` principals (because F12 shipped without any such grant); that assertion is amended to permit exactly the six `retail-region-*` groups + `retail-hq` (= the seven FR-013 principals) on the two chain-wide views, and to keep the no-regional-grant rule for every other object in the file. The task explicitly names the assertion that changes so tasks.md can carry it cleanly. |
| 13. `observer_principal_id` bundle variable had no declaration (plan review) | A new variable `observer_principal_id` is declared in `stream/databricks.yml` (the F12 stream bundle). A new one-shot job `grant_observer` in the same bundle runs `src/01d_stream_observer_grants.sql` with that variable as its parameter. The variable is set by hand per environment (there is no central identity registry). |
| 14. `LAG_SOURCE` vs `SOURCE` drift (plan review) | Resolved: `LAG_SOURCE` is the single make variable, passed as `make f13-alert-demo LAG_SOURCE=workspace` (valid make syntax). The demo also queries Prometheus (`curl /api/v1/query?query=retail_lag_collect_success`) and reads the `source` label from that sample to confirm the running exporter container's `LAG_SOURCE` matches. No new exporter endpoint — `contracts/metrics.md` already defines `retail_lag_collect_success{source}`. A mismatch tells the operator to run `make f13-restart-exporter LAG_SOURCE=<X>` which writes the value into `observability/local/.env` and recreates the container. |
| 15. `DATABRICKS_TOKEN` PAT fallback conflicts with FR-016 (plan review) | Resolved. The workspace path requires `DATABRICKS_HOST` + `DATABRICKS_CLIENT_ID` + `DATABRICKS_CLIENT_SECRET` from the observer principal. Although the Databricks SDK accepts `DATABRICKS_TOKEN` by default, the exporter **rejects it at startup** on the workspace path (fails fast if `LAG_SOURCE=workspace` and `DATABRICKS_TOKEN` is set), and `observability/local/compose.yml` only passes the three OAuth env vars to the container. `contracts/configuration.md` lists all four and explicitly says `DATABRICKS_TOKEN` is refused. Research R8 is amended to reflect the explicit rejection. |
| 16. Workspace NOT RUN ticks could read as done (plan review) | `gates.md` carries a top-level "Unverified items" section listing every NOT RUN task with the same wording as the F7/F9/F10/F11/F12 gates.md pattern, so a reader scanning the gates record sees the unverified set at a glance. |

## Project Structure

```text
specs/013-observability-core/   plan.md research.md data-model.md quickstart.md contracts/ (gates.md, tasks.md later)
observability/local/
  compose.yml  .env.example  README.md  alert_demo.py
  prometheus/{prometheus.yml,rules.yml,rules_test.yml}
  alertmanager/alertmanager.yml
  grafana/provisioning/{datasources,dashboards}/
  dashboards/retail-core.json
  exporters/{lag_exporter.py,requirements.txt,Dockerfile}
  receiver/{webhook_receiver.py,Dockerfile}
adapters/pos-adapter/src/main/java/com/retailforecast/pos/metrics/MetricsServer.java
src/01d_stream_observer_grants.sql
scripts/
  run_adapter_local.sh                    (Java adapter wrapper: root .env without the cloud keys)
tests/observability/
```

Modified: `adapters/pos-adapter/` (`build.gradle`, `AdapterProperties`, `application.yml`, `BackfillJob`,
`BackfillRunner`, README), `docker-compose.kafka.yml`, `src/01c_stream_reconciliation.sql` (adds the health view + the chain-wide grants on both `v_sales_stream_status` and `v_stream_reconciliation_health`), `stream/databricks.yml` (declares `observer_principal_id` variable + `grant_observer` one-shot job), `tests/sql_harness.py`, `tests/test_stream_ingest_sql.py` (grant assertions amended), `tests/test_access_control_sql.py` (unchanged behaviourally, but a new test `test_v_sales_comparison_all_has_no_grants` scans every SQL file for the forbidden grant), `requirements-test.txt`, `pyproject.toml` (test path), `Makefile`, `.env.example`
(adapter metrics settings only — the three observer `DATABRICKS_HOST`/`DATABRICKS_CLIENT_ID`/`DATABRICKS_CLIENT_SECRET` env vars live in `observability/local/.env.example`, not the root, because they belong to the sidecar container; see `contracts/configuration.md` for the split), `observability/local/.env.example` (adds the three observer env vars), `scripts/run_adapter_local.sh` (new file), `src/stream_lag_lib.py` (docstring only: remove the "The reader must be in `retail-hq`" line and replace with a note that the view is granted to the seven retail groups per FR-013), `README.md`, `CLAUDE.md`, `docs/plan.md`, `specs/008-region-row-filters/contracts/access-matrix.md` (a new "On-demand stream views (F13)" section AFTER the parsed main table — the main table and `tests/test_access_control_sql.py`'s parser are untouched, the two views sit outside the parsed region as a prose note). The `contracts/configuration.md` note about `DATABRICKS_TOKEN` rejection is already in that file; no change needed there.

## Implementation order (for tasks.md)

T001 slice (adapter endpoint, Kafka listener, Prometheus + Alertmanager + receiver, `scripts/run_adapter_local.sh` wrapper, plus `observability/local/README.md` naming three values that match `contracts/alert.md`: scrape interval 5 s, evaluation interval 5 s, and the 300 s threshold on offset age — no `for` clause, per `contracts/alert.md`); adapter tests and settings; exporter local lag with tests (US1); dashboard; rule, routing, receiver and demo (US2, local path); health view and chain-wide grants in `01c`, observer-grants file `01d` with `EXECUTE IMMEDIATE` per statement + `grant_observer` bundle job (declares `observer_principal_id` variable with default `""`), reconciliation collection by the exporter (US3); workspace lag (NOT RUN); workspace branch of `alert_demo.py` with `LAG_SOURCE=workspace` (NOT RUN); documentation tasks covering the "Spec review warnings" amendment list: (a) amend `docs/plan.md` F13 Scope per spec warning 2 (align FR-008/FR-016 phrasing in the design doc), (b) remove the "D1 unconfirmed" checklist note per spec warning 8, (c) amend spec.md D1 wording per spec warning 9 ("v_sales_batch_vs_stream unchanged in rows, columns, filter and grant"), (d) amend spec.md FR-010 to name three supporting panels per spec warning 10, (e) add the new "On-demand stream views (F13)" prose section to F7's `specs/008-region-row-filters/contracts/access-matrix.md` AFTER the parsed main table, (f) update every file that still says `v_sales_stream_status` is retail-hq-only — this includes `README.md` ("`v_sales_stream_status` (HQ)", "The lag command needs a `retail-hq` login") AND the `workspace_progress` docstring in `src/stream_lag_lib.py` ("The reader must be in `retail-hq`") — so they reflect the F13 widening to the seven retail groups. The same documentation task adds a new "F13 observability" section to the main README per FR-018: how to run the local stack (`docker compose -f observability/local/compose.yml up -d`), how to run the demo (`make f13-alert-demo LAG_SOURCE=local`), how to open Grafana (`http://127.0.0.1:${GRAFANA_PORT}`), and a short pointer to `specs/013-observability-core/quickstart.md` for the workspace path.

## Risks

- Linux engines cannot reach loopback-bound host ports from containers; the override is documented, not tested.
- Changing the Kafka listeners recreates the F11 broker container; if the topic is lost, run `make f12-reset`.
- Whether `CREATE OR REPLACE VIEW` keeps grants in Unity Catalog is not verified; the documentation says to rerun
  `01d` after `01c`.
- A replayed day with another seed shows as a reconciliation difference (F11: one seed per topic).

## Complexity Tracking

| Addition | Why Needed | Simpler Alternative Rejected Because |
|----------|------------|--------------------------------------|
| Extra Kafka listener | A container must get an advertised address it can reach | Joining the F11 network makes the stack fail when F11 is down |
| Internal view `v_sales_comparison_all` | The health view needs the comparison without the session-user filter | A second copy of the SQL would drift |
