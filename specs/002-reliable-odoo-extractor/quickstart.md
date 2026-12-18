# Quickstart: validating the feature

Prerequisites: `pip install -r requirements-dev.txt` (includes `pytest-cov` after this feature). No Odoo or network is needed for the automated checks.

## 1. Automated checks (covers SC-001 to SC-007)
```
ruff check .
pytest --cov --cov-fail-under=80
```
Expect all green, with coverage of `odoo/` (seed script excluded) at 80% or more.

## 2. Retries (SC-003, SC-004)
`pytest tests/odoo/test_client_retry.py -v`: two 503s then success gives two `retry` events; a 401 raises `OdooAuthError` with no retry.

## 3. No lost changes (SC-001, SC-002)
`pytest tests/odoo/test_watermark.py -v`: a failed or skipped upload leaves `extract_state.json` byte-identical, and a model delivered before a failing one keeps its new marker.

## 4. Log shape and secrets (SC-005, SC-006)
`pytest tests/odoo/test_logging_and_secrets.py -v`: every captured line parses as JSON, and the fake key is found nowhere.

## 5. Optional live smoke test
With Odoo up (`cd odoo && docker compose up -d`, then the seed script):
```
python odoo/odoo_extract.py --out ./extract 2>run.log      # local only
cmp odoo/extract_state.json <saved copy>                   # markers unchanged
python -c "import json; [json.loads(l) for l in open('run.log')]"
python odoo/odoo_extract.py --volume /Volumes/workspace/retail_demo/raw   # needs databricks auth login
```
Stop Odoo mid-run to see `retry` events and a final exit code of 1.

Contracts: [cli.md](./contracts/cli.md), [log-events.md](./contracts/log-events.md). Entities: [data-model.md](./data-model.md).
