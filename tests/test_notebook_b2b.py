"""F5 behaviour of src/04_demand_forecast.py, run offline with tests/notebook_harness.py.

Covers T021/T022/T038 notebook checks (B2B step before any registration, demand_type position, one write,
NULL discount_pct, b2b_* params, metrics and tag), the guard for a gold_crm_opportunities table without
the F5 columns (T032 not deployed: B2B skipped, retail rows as without F5), and dashboard datasets 5 and 6
on DuckDB. No Databricks, MLflow or Odoo.
"""
from __future__ import annotations

import re

import duckdb
import numpy as np
import pandas as pd
import pytest

import forecast_lib as f
from notebook_harness import CRM_COLUMNS_BEFORE_F5, CRM_COLUMNS_F5, REPO, UNIT_PRICES, crm_table, run_notebook

# Fixture: stores S1 and S2, categories Food (P1, P2) and Drink (P3); last sales day 2025-04-30.
F4_COLUMNS = ["sale_date", "store_id", "product_id", "category", "region", "discount_pct", "forecast_units",
              "forecast_p10", "forecast_p90", "model_version", "model_version_p10", "model_version_p90",
              "model_set_run_id", "created_at"]
F5_COLUMNS = F4_COLUMNS[:5] + ["demand_type"] + F4_COLUMNS[5:]
KEYS = ["sale_date", "store_id", "product_id"]


def opportunity(opportunity_id, store_id="S1", category="Food", value=3000.0, status="won", closed="2025-03-10",
                start="2025-03-15", end=None, active=True):
    return {"opportunity_id": opportunity_id, "opportunity_name": f"Customer {opportunity_id}: monthly supply",
            "customer_id": opportunity_id, "customer_name": f"Customer {opportunity_id}", "store_id": store_id,
            "status": status, "expected_revenue": value, "closed_date": closed, "b2b_category": category,
            "contract_start_date": start, "contract_end_date": end, "active": active}


OPPORTUNITIES = [
    opportunity(1),                                                                        # backtest and forecast
    opportunity(2, store_id="S2", category="Drink", closed="2025-04-20", start="2025-05-01",
                end="2025-05-31"),                                                         # won after the cutoff
    opportunity(3, closed=None, start="2025-03-01"),                                       # no close date
    opportunity(4, status="lost"),                                                         # not won
]


def before_f5(rows):
    return crm_table(rows, columns=CRM_COLUMNS_BEFORE_F5)


@pytest.fixture(scope="module")
def full():
    return run_notebook(crm_table(OPPORTUNITIES))


@pytest.fixture(scope="module")
def skipped():
    return run_notebook(before_f5(OPPORTUNITIES))


def retail_values(run):
    fc = run.forecast
    r = fc[fc["demand_type"] == f.DEMAND_RETAIL]
    return r[KEYS + ["category", "region", "discount_pct", "forecast_units", "forecast_p10", "forecast_p90"]] \
        .sort_values(KEYS).reset_index(drop=True)


# --------------------------------------------------------------------------------------------
# With the F5 columns (T021, T022, T038)
# --------------------------------------------------------------------------------------------

def test_full_run_writes_retail_and_b2b_rows_in_one_write(full):
    fc = full.forecast
    assert list(fc.columns) == F5_COLUMNS
    assert [e for e in full.events if e == ("table", "gold_demand_forecast")] == [("table", "gold_demand_forecast")]
    # Written after the three aliases moved (F4 order kept).
    last_alias = max(i for i, e in enumerate(full.events) if e[0] == "alias")
    assert full.events.index(("table", "gold_demand_forecast")) > last_alias
    b2b = fc[fc["demand_type"] == f.DEMAND_B2B]
    assert len(b2b) > 0 and set(fc["demand_type"]) == {f.DEMAND_RETAIL, f.DEMAND_B2B}
    assert b2b["product_id"].isna().all() and b2b["discount_pct"].isna().all()
    assert (b2b["forecast_p10"] == b2b["forecast_units"]).all() and (b2b["forecast_p90"] == b2b["forecast_units"]).all()
    assert fc.loc[fc["demand_type"] == f.DEMAND_RETAIL, "product_id"].notna().all()
    for col in ("model_version", "model_version_p10", "model_version_p90", "model_set_run_id", "created_at"):
        assert fc[col].nunique() == 1
    assert "discount_pct" in full.with_columns  # NaN -> NULL on write
    assert not b2b.duplicated(["sale_date", "store_id", "category"]).any()


def test_full_run_b2b_units_follow_the_contracts(full):
    b2b = full.forecast[full.forecast["demand_type"] == f.DEMAND_B2B]
    # Forecast window 2025-05-01..2025-05-28: contracts 1 and 3 (S1 Food) and 2 (S2 Drink) contribute.
    assert set(zip(b2b["store_id"], b2b["category"])) == {("S1", "Food"), ("S2", "Drink")}
    assert full.metrics[(full.run_id("final"), "b2b_contracts_used")] == 3
    assert full.metrics[(full.run_id("final"), "b2b_contracts_excluded_not_won")] == 1
    assert full.metrics[(full.run_id("final"), "b2b_rows_forecast")] == len(b2b)


def test_full_run_backtest_metrics_params_and_tag(full):
    metrics, params, tags = full.of_run("metrics", "backtest"), full.of_run("params", "backtest"), full.of_run("tags", "backtest")
    for g in ("all", "with_contracts", "without_contracts"):
        assert f"b2b_stores_{g}" in metrics
    for key in ("b2b_wape_all_with", "b2b_wape_all_without", "b2b_bias_all_with", "b2b_bias_all_without",
                "b2b_units_backtest_total", "b2b_contracts_used", "b2b_contracts_start_defaulted",
                "b2b_contracts_start_clamped"):
        assert key in metrics
    for r in f.B2B_EXCLUSION_REASONS:
        assert f"b2b_contracts_excluded_{r}" in metrics
    # At the cutoff: contract 2 (won after it) and contract 3 (no close date) are after_cutoff.
    assert metrics["b2b_contracts_excluded_after_cutoff"] == 2
    assert metrics["b2b_contracts_used"] == 1
    assert params["b2b_price_window_days"] == f.B2B_PRICE_WINDOW_DAYS
    assert {"b2b_price_food", "b2b_price_drink", "b2b_price_source_food", "b2b_price_source_drink"} <= set(params)
    assert "b2b_actuals_note" in tags and "b2b_skipped_reason" not in tags
    assert "b2b_skipped_reason" not in full.of_run("tags", "final")


def test_discount_pct_nan_becomes_null_and_retail_discounts_are_kept(full):
    # The written frame is the result of the notebook's own withColumn expression (evaluated by the harness
    # with Spark semantics: NULL is None, NaN stays NaN), so an identity expression would fail here.
    before, after = full.column_changes["discount_pct"]
    is_b2b = (full.forecast["demand_type"] == f.DEMAND_B2B).to_numpy()
    assert is_b2b.any() and (~is_b2b).any()
    assert before[is_b2b].isna().all()
    assert all(v is None for v in after[is_b2b])                        # SQL NULL, not NaN
    retail_before, retail_after = before[~is_b2b], after[~is_b2b]
    assert retail_before.notna().all()
    assert all(isinstance(v, float) and v == v for v in retail_after)  # no retail value turned NULL or NaN
    assert retail_after.astype(float).tolist() == retail_before.astype(float).tolist()
    pd.testing.assert_series_equal(full.forecast["discount_pct"], after, check_names=False)


@pytest.mark.parametrize("failing", ["prepare_contracts", "b2b_known_units", "category_prices",
                                     "b2b_forecast_rows", "validate_b2b_rows"])
def test_b2b_failure_stops_before_any_run_registration_or_write(failing):
    # FR-016: the forecast-window B2B step, including building and validating the B2B table rows, runs
    # before the backtest and before any registration or alias move (contracts/gold-demand-forecast.md 3).
    with pytest.raises(RuntimeError, match=f"simulated failure in {failing}") as info:
        run_notebook(crm_table(OPPORTUNITIES), failing={failing})
    rec = info.value.notebook_run
    assert rec.events == [] and rec.tables == {}


@pytest.mark.parametrize("failing", ["b2b_backtest_comparison", "category_prices#2", "prepare_contracts#2",
                                     "b2b_known_units#2"])
def test_backtest_b2b_failure_stops_before_accuracy_registration_or_forecast_write(failing):
    # FR-016 for the second B2B step (contracts and prices at the cutoff, inside the backtest run): it must
    # fail before the forecast_accuracy write, any registration, version tag or alias move, and the
    # forecast write.
    with pytest.raises(RuntimeError, match=f"simulated failure in {failing.split('#')[0]}") as info:
        run_notebook(crm_table(OPPORTUNITIES), failing={failing})
    rec = info.value.notebook_run
    assert rec.events == [("run", "backtest")]
    assert rec.tables == {}


# --------------------------------------------------------------------------------------------
# Without the F5 columns (T032 not deployed yet): B2B is skipped, the job does not fail
# --------------------------------------------------------------------------------------------

def test_skipped_run_completes_with_retail_rows_only(skipped):
    fc = skipped.forecast
    assert list(fc.columns) == F5_COLUMNS
    assert set(fc["demand_type"]) == {f.DEMAND_RETAIL}
    assert fc["product_id"].notna().all()
    assert [e[0] for e in skipped.events].count("model") == 3
    assert [e[0] for e in skipped.events].count("alias") == 3


def test_skipped_run_retail_rows_match_the_full_run(full, skipped):
    # Retail values, row count and F4 metrics do not depend on the B2B step.
    pd.testing.assert_frame_equal(retail_values(skipped), retail_values(full))
    assert len(skipped.forecast) == (full.forecast["demand_type"] == f.DEMAND_RETAIL).sum()
    for run in ("backtest", "final"):
        f4_full = {k: v for k, v in full.of_run("metrics", run).items() if not k.startswith("b2b_")}
        f4_skipped = {k: v for k, v in skipped.of_run("metrics", run).items() if not k.startswith("b2b_")}
        assert f4_skipped.keys() == f4_full.keys()
        for k in f4_full:
            assert f4_skipped[k] == pytest.approx(f4_full[k], nan_ok=True), k
    pd.testing.assert_frame_equal(skipped.tables["forecast_accuracy"], full.tables["forecast_accuracy"])


def test_skipped_run_logs_the_reason(skipped):
    missing = ["b2b_category", "contract_start_date", "contract_end_date", "active"]
    for run in ("backtest", "final"):
        reason = skipped.of_run("tags", run)["b2b_skipped_reason"]
        assert all(c in reason for c in missing)
        metrics = skipped.of_run("metrics", run)
        assert metrics["b2b_contracts_used"] == 0
        assert all(metrics[f"b2b_contracts_excluded_{r}"] == 0 for r in f.B2B_EXCLUSION_REASONS)
    assert skipped.of_run("metrics", "final")["b2b_rows_forecast"] == 0
    assert any("B2B known demand skipped" in w for w in skipped.warnings)
    assert any("B2B known demand skipped" in line for line in skipped.printed)


@pytest.mark.parametrize("crm", [
    pytest.param(None, id="no-crm-table"),
    pytest.param(crm_table(OPPORTUNITIES, columns=[c for c in CRM_COLUMNS_F5 if c != "active"]), id="one-column-missing"),
])
def test_skip_also_covers_a_missing_table_or_a_single_missing_column(crm):
    # Stopped right after the B2B step (split_backtest raises) to keep the test fast; the full skipped
    # run is checked above.
    with pytest.raises(RuntimeError, match="simulated failure in split_backtest") as info:
        run_notebook(crm, failing={"split_backtest"})
    rec = info.value.notebook_run
    reason = next(w for w in rec.warnings if "B2B known demand skipped" in w)
    if crm is None:
        assert all(c in reason for c in ("b2b_category", "active", "contract_start_date", "contract_end_date"))
    else:
        assert "active" in reason and "b2b_category" not in reason and "contract_start_date" not in reason
    assert any(line.startswith("B2B forecast window") and ": 0 contracts used" in line for line in rec.printed)
    assert rec.events == [] and rec.tables == {}


# --------------------------------------------------------------------------------------------
# Dashboard datasets 5 and 6 on DuckDB (consumers.md)
# --------------------------------------------------------------------------------------------

def _dataset(sql: str, name: str, nxt: str) -> str:
    block = sql.split(name)[1].split(nxt)[0]
    block = block[block.index("SELECT"):block.rindex(";")]
    return block.replace("workspace.retail_demo.", "retail_demo.").replace("INTERVAL 12 WEEKS", "INTERVAL 12 WEEK")


def _datasets(run):
    from notebook_harness import FIXTURES, IDS
    sql = (REPO / "src" / "03_dashboard_queries.sql").read_text(encoding="utf-8")
    fc = run.forecast.copy()
    fc["sale_date"] = pd.to_datetime(fc["sale_date"])
    sales = pd.read_csv(FIXTURES / "sales.csv", parse_dates=["sale_date"], dtype=IDS)
    products = pd.read_csv(FIXTURES / "products.csv", dtype=IDS)
    products["product_name"], products["unit_price"] = products["product_id"], products["product_id"].map(UNIT_PRICES)
    stores = pd.read_csv(FIXTURES / "stores.csv", dtype=IDS)
    stores["store_name"] = stores["store_id"]
    con = duckdb.connect()
    con.execute("CREATE SCHEMA retail_demo")
    for name, df in {"gold_demand_forecast": fc, "gold_daily_sales": sales.merge(products[["product_id", "category"]]),
                     "forecast_accuracy": run.tables["forecast_accuracy"], "dim_store": stores,
                     "dim_product": products}.items():
        con.register("t", df)
        con.execute(f"CREATE TABLE retail_demo.{name} AS SELECT * FROM t")
        con.unregister("t")
    d5 = con.execute(_dataset(sql, "-- Dataset 5: actual_and_forecast_weekly", "-- Dataset 6")).df()
    d6 = con.execute(_dataset(sql, "-- Dataset 6: forecast_watchlist", "-- ====")).df()
    con.close()
    return fc, d5, d6


def test_dashboard_datasets_with_b2b_rows(full):
    fc, d5, d6 = _datasets(full)
    b2b, forecast = d5[d5["series"] == "b2b_contracts"], d5[d5["series"] == "forecast"]
    assert set(d5["series"]) == {"actual", "forecast", "b2b_contracts"}
    assert b2b["units"].sum() == pytest.approx(fc.loc[fc["demand_type"] == "b2b", "forecast_units"].sum())
    assert forecast["units"].sum() == pytest.approx(fc.loc[fc["demand_type"] == "retail", "forecast_units"].sum())
    assert (forecast["units"].sum() + b2b["units"].sum()) == pytest.approx(fc["forecast_units"].sum())
    assert np.allclose(b2b["units_p10"], b2b["units"]) and np.allclose(b2b["units_p90"], b2b["units"])
    assert len(d6) > 0 and d6["product_name"].notna().all()


def test_dashboard_datasets_after_a_skipped_b2b_step(full, skipped):
    # The table always has demand_type, so datasets 5 and 6 run after a skipped B2B step too.
    _, d5, d6 = _datasets(skipped)
    _, d5_full, d6_full = _datasets(full)
    assert set(d5["series"]) == {"actual", "forecast"}
    pd.testing.assert_frame_equal(d5.reset_index(drop=True),
                                  d5_full[d5_full["series"] != "b2b_contracts"].reset_index(drop=True))
    pd.testing.assert_frame_equal(d6, d6_full)


def test_dashboard_datasets_5_and_6_state_the_demand_type_dependency():
    sql = (REPO / "src" / "03_dashboard_queries.sql").read_text(encoding="utf-8")
    for name, nxt in (("-- Dataset 5:", "SELECT"), ("-- Dataset 6:", "SELECT")):
        header = sql.split(name)[1].split(nxt)[0]
        assert re.search(r"demand_type.*src/04_demand_forecast\.py", header, re.S), name
