# F12 streaming ingest (README, "Streaming ingest"). PYTHON: an interpreter (3.11+) with requirements-stream.txt installed.
PYTHON ?= python
# The same precedence as the runner: the environment, then .env, then the default. Relative to the repository root.
STREAM_DIR := $(or $(STREAM_DIR),$(shell sed -n 's/^STREAM_DIR=//p' .env 2>/dev/null | tail -1),tmp/stream)
export STREAM_DIR

.PHONY: f12-local f12-reset f12-it

f12-local:
	$(PYTHON) src/01b_stream_ingest.py

# Forget the local table, checkpoint and status; the next start reads the topic from the beginning. Keeps the jar cache.
f12-reset:
	rm -rf "$(STREAM_DIR)/bronze_sales_stream" "$(STREAM_DIR)/checkpoints/sales_stream" "$(STREAM_DIR)/status.json"

f12-it:
	STREAM_IT=1 $(PYTHON) -m pytest -v tests/test_stream_ingest_avro.py

.PHONY: f12-reconcile
# Local batch against stream, with the SQL of the workspace view
f12-reconcile:
	$(PYTHON) src/stream_reconcile_local.py

.PHONY: f12-lag
# One JSON object (contracts/lag.md). Workspace: make f12-lag SOURCE=workspace WAREHOUSE_ID=<id>
SOURCE ?= local
f12-lag:
	@$(PYTHON) src/stream_lag_lib.py --source $(SOURCE) $(if $(WAREHOUSE_ID),--warehouse-id $(WAREHOUSE_ID))

.PHONY: f12-stop-stream f12-start-stream
# Workspace path (not run yet). Both need BUNDLE_VAR_stream_service_principal and a Databricks login.
f12-stop-stream:
	cd stream && databricks pipelines stop retail_stream_pipeline

f12-start-stream:
	cd stream && databricks bundle run retail_stream_pipeline --no-wait

.PHONY: f13-backfill f13-restart-exporter f13-alert-demo
# F13 observability (observability/local/README.md). LAG_SOURCE=local (default) or workspace (not run).
LAG_SOURCE ?= local

# One paced day with the metrics endpoint kept up 15 s, so that the dashboard gets it.
# check-source first so a mismatch between the running exporter and the requested source fails fast,
# before publishing to a different broker (local Docker vs Confluent Cloud).
f13-backfill:
	$(PYTHON) observability/local/alert_demo.py check-source --source $(LAG_SOURCE)
	$(PYTHON) observability/local/alert_demo.py backfill --source $(LAG_SOURCE)

# Point the running lag exporter at the other source
f13-restart-exporter:
	$(PYTHON) observability/local/alert_demo.py set-source --source $(LAG_SOURCE)
	LAG_SOURCE=$(LAG_SOURCE) docker compose -f observability/local/compose.yml up -d --force-recreate lag-exporter

# Stop the consumer for six minutes and watch the alert fire, reach the receiver and resolve (about ten minutes)
f13-alert-demo:
	$(PYTHON) observability/local/alert_demo.py demo --source $(LAG_SOURCE)

.PHONY: f13b-up f13b-down f13b-agent-drill
# F13b optional extensions: OBSERVABILITY_EXT=none (default), local or datadog (observability/local/README.md)
f13b-up:
	$(PYTHON) observability/local/ext.py up

f13b-down:
	$(PYTHON) observability/local/ext.py down

# The Datadog Agent against a local stand-in on a network with no route out: no account, nothing leaves the machine
f13b-agent-drill:
	$(PYTHON) observability/local/ext.py drill

.PHONY: datadog-apply
# Create or update the Datadog dashboard and monitor (observability/datadog/README.md). Needs an account; not run.
datadog-apply:
	$(PYTHON) observability/datadog/apply.py

.PHONY: f21-stuck-consumer f21-poison-message f21-registry-down f21-broker-restart
# F21 Kafka onboarding lab (docs/kafka/README.md): four drills on the local F11 stack. Each prints a normalized
# transcript and compares it with docs/kafka/drills/<name>.expected.txt. WAIT=1 pauses for Enter before the fix.
f21-stuck-consumer:
	$(PYTHON) scripts/kafka_drill.py stuck-consumer $(if $(WAIT),--wait)

f21-poison-message:
	$(PYTHON) scripts/kafka_drill.py poison-message $(if $(WAIT),--wait)

f21-registry-down:
	$(PYTHON) scripts/kafka_drill.py registry-down $(if $(WAIT),--wait)

f21-broker-restart:
	$(PYTHON) scripts/kafka_drill.py broker-restart $(if $(WAIT),--wait)

.PHONY: f21-monitoring f21-monitoring-down
# F21 second Grafana dashboard "Kafka lab": the F13 core stack plus the lab exporter (docs/kafka/monitoring.md).
# `make f13b-up` replaces this override (it removes orphan services).
f21-monitoring:
	docker compose -f observability/local/compose.yml -f observability/local/compose.kafka-lab.yml up -d --build

f21-monitoring-down:
	docker compose -f observability/local/compose.yml up -d --remove-orphans
