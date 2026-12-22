# Quickstart: validating the feature

## Local

```bash
pip install -r requirements-dev.txt
docker run -d --rm -p 55432:5432 -e POSTGRES_PASSWORD=test postgres:17
export REVIEW_TEST_DSN=postgresql://postgres:test@localhost:55432/postgres
ruff check . && sqlfluff lint src && pytest --cov --cov-fail-under=80
```

Expected: all pass; without `REVIEW_TEST_DSN` the Postgres tests are reported as skipped.

## Workspace

Prerequisites: gates in [research.md](./research.md) pass; the `retail-*` groups exist; the deployer and job identity are in `retail-hq`; two test users in different region groups.

```bash
databricks bundle deploy --profile <PROFILE>
databricks bundle run retail_daily --profile <PROFILE>
databricks bundle run forecast_review --profile <PROFILE>   # starts the app
```

| Check | Expected |
| --- | --- |
| Regional user opens the app | only that region's stores (SC-006); values equal the weekly sums of `gold_demand_forecast` |
| Load a store when warm, 20 times | at least 19 under 2 seconds (SC-001) |
| Adjust without reason, or with -1, 1.5, 100001 | refused, nothing stored |
| Adjust with a reason, then approve | under 1 minute (SC-002); line locked |
| Same line open in two sessions, both save | the second is told to reload |
| `databricks bundle run retail_sync_approvals`, twice | one row per approved line; second run inserts 0 |
| Query `gold_forecast_approved` as each user | only own regions; `retail-hq` sees all |
| A regional user and a no-group user query `<review_catalog>.forecast_review.change_record` and `approved_line` | permission denied |
| User with `CAN_USE` and no retail group | "you have no stores", no figures |

Table and rules: [data-model.md](./data-model.md), [contracts/](./contracts/). The app stops after 24 hours on Free Edition; run it again to restart.
