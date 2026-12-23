# Quickstart: validate the forecast client and demo

Commands run from the repository root. Sections A and B need no account. What has been run is in "Local results" of
[gates.md](./gates.md); section D has not been run.

## A. Checks (no broker, no workspace)

1. `pip install -r requirements-dev.txt`
2. `./gradlew :pos-adapter:test` (runs the client module too)
3. `pytest tests/forecast_demo`, `ruff check .`

Expected: FR-020; contract fixture and both schemas in step.

## B. Local walkthrough (SC-003: within 15 minutes with F11 working)

The commands set `FORECAST_ENDPOINT_URL` to the stand-in themselves. Keep that: a root `.env` filled in for F14 holds
the workspace URL, and only a value set on the command wins over it. If you change `STANDIN_PORT`, change the URL too.

1. `docker compose -f docker-compose.kafka.yml up -d --wait` (now creates both topics; rerun it on an old stack)
2. In a second terminal: `python3.11 -m venv .venv && . .venv/bin/activate`,
   `pip install -r apps/forecast_demo/requirements.txt`, then `python apps/forecast_demo/standin.py`
3. One day with enrichment:

   ```bash
   ADAPTER_ENRICH_FORECAST=true FORECAST_ENDPOINT_URL=http://127.0.0.1:8077/invocations \
   ADAPTER_FROM_DATE=2026-11-24 ADAPTER_TO_DATE=2026-11-24 scripts/run_adapter_local.sh
   ./gradlew :pos-adapter:printEvents --args='5 retail.sales.forecast.v1'
   ```

   Expected: exit 0; `forecast_events_published` equals `events_published`; all `not_enriched_*` are 0; events show
   `forecast_source=standin`.
4. Start the demo:

   ```bash
   FORECAST_ENDPOINT_URL=http://127.0.0.1:8077/invocations streamlit run apps/forecast_demo/app.py
   ```

   Submit a day inside the window (numbers, warning, row), then 2027-01-15
   (refusal, no number).

## C. Other cases (same variables as B3)

| Do | Expected |
| --- | --- |
| dates 2026-10-01 | lines published, `not_enriched_out_of_window` equals them, exit 0 |
| stand-in stopped before the run | after about 3 minutes, lines published, `not_enriched_unreachable`, exit 1 |
| `ADAPTER_ENRICH_FORECAST=yes` | exit 2, nothing published |
| switch unset | same events and summary fields as before the feature; second topic unchanged |
| Ctrl-C while waiting for a stopped stand-in | ends within 30 s with F11's exit code |
| default week, on and off | time with enrichment at most twice (SC-004); record both |

## D. Workspace and Confluent Cloud (NOT RUN; gates in [plan.md](./plan.md))

Deploy F14, set `FORECAST_ENDPOINT_URL` and a scoring-principal token in `.env`, repeat B3 and B4 without the
`FORECAST_ENDPOINT_URL=` setting on the commands (so the `.env` value applies), with a named profile for the row read. Never the `DEFAULT` profile. Cloud: see [contracts/enriched-event.md](./contracts/enriched-event.md).
