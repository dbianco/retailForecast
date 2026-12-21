# Retail Forecast · F1–F10 integration notes

This branch is a development exercise based on main. The first Claude specification review requested changes. The revised specification has not yet received a second verdict. Local results are separate from workspace acceptance.

## Reproduce the checks

Use Python 3.13 in a clean virtual environment. Install requirements-dev.txt, then run:

    ruff check .
    sqlfluff lint src
    python -m pytest -q --cov=odoo_client --cov=odoo_extract --cov-fail-under=80
    python tests/backtest_local.py

The last command trains three models on the checked-in retail data only. On Windows with four OpenMP threads the 28-day holdout had 13,440 observations, 78.91% interval coverage and 33.93% WAPE. The B2B comparison needs CRM data in the workspace.

## Deployment sequence

1. F1. Configure the protected GitHub environment retail-validation with required reviewers, DATABRICKS_HOST and a least-privilege DATABRICKS_TOKEN as secrets, and RETAIL_WAREHOUSE_ID as a variable. Require checks and bundle on main. Never approve untrusted code for that environment. Verify workspace authentication and feature availability before use. Run databricks bundle validate --var warehouse_id=YOUR_ID. No deploy is performed by CI.
2. F7. Run src/00_setup.sql before creating pipeline objects. Provision retail-hq and retail-region-{amba,centro,cuyo,noa,patagonia,costa} account groups. Use a dedicated HQ pipeline identity. Test filters on all three gold views, the customer email mask, metric view, Genie and viewer-credential dashboard with three non-admin identities (HQ, Centro, no membership). Do not grant access to unprotected base tables or derived forecasts across regions. If account groups or policies are unavailable use a full workspace.
3. F2–F3. Run the normal Odoo extract daily with --volume /Volumes/workspace/retail_demo/raw. Run the same command with --reconcile once before the first refresh and weekly thereafter. Use the same full-read CRM identity. Snapshot contents are authoritative, including empty lists. Check record rules before enabling reconciliation. Audit rows keep first detection and current deletion status. Verify an archived lead remains visible and a deleted lead disappears. Do not overlap extract runs.
4. F6. Run the generator into a fresh raw volume, including inventory. Do not append duplicate sales to an existing streaming source. Deliveries cover three-day cycles interrupted by stock-outs. Run the pipeline then the forecast. Order quantity covers seven days at summed daily p90 less stock, floored at zero. Enable the paused SQL alert only after testing a pair with less than three days of cover.
5. F4–F5. Check MLflow backtest metrics and champion aliases for demand_forecast, demand_forecast_p10 and demand_forecast_p90. The won date is both the contract start and first known date. Standard CRM tags carry category without an Odoo module, with a legacy name fallback. Divide monthly value by mean SKU price, calendar days and SKU count. Contracts recur indefinitely. The overlay is additive, not a learned feature. Daily bounds are clipped around the point prediction. The weekly table shows summed daily bounds, not a weekly confidence band.
6. F8. Dashboard source is src/dashboards/retail.lvdash.json. Its ten datasets use the bundle's dataset catalog and schema. The original pipeline still targets workspace.retail_demo. This initial table layout is generated locally and needs workspace rendering. Edit in AI/BI, export the JSON, review the diff, commit, deploy to development and verify all pages before publishing.
7. F9. Provision Lakebase and run planner/schema.sql as owner. Grant the app only SELECT and INSERT on forecast_events plus sequence usage. Configure planner-db and planner-warehouse-path as secret resources, enable user authorization for SQL, grant retail-planners app access and appropriate Unity Catalog reads. Deploy planner/ as a Streamlit Databricks App. Register Lakebase as planner_db and schedule planner/sync.sql after approvals. Test simultaneous approvals, rejected post-approval edits and store latency under two seconds. No live app or sync job is provisioned here.
8. F10. In a separate Odoo test database create Health: high, Health: medium and Health: low contact tags. Configure the retail-writeback scope with url, db and api-key for a dedicated user with company read/tag update and tag read only. Run customer_health_preview after refresh. It defaults to dry-run. Review counts in staging before using --apply and verify a second run makes no writes. Positive won value over 90 days adds 35 points, open pipeline 25, a win within 30 days 20 and rising win rate 20. High starts at 70, medium at 30.

Pending validation includes Databricks resource compatibility, real permissions, dashboard rendering, Lakebase synchronization and live Odoo integration. Do not treat local test results as approval to deploy.
