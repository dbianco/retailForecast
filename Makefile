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
