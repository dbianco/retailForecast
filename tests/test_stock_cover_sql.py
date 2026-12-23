"""Stock cover, suggested order, low-cover alert and dashboard dataset 11 (F6), run in DuckDB."""
import re
from pathlib import Path

import pandas as pd
import pytest
from sql_harness import (
    LOW_COVER_ALERT_SQL,
    STOCK_COVER_SQL,
    adapt,
    build_stock_cover_db,
    split_notebook_statements,
)

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
INVENTORY = FIXTURES / "silver_inventory_f6.csv"
FORECAST = FIXTURES / "gold_demand_forecast_f6.csv"
DASHBOARD_SQL = ROOT / "src" / "03_dashboard_queries.sql"


@pytest.fixture
def con():
    return build_stock_cover_db(INVENTORY, FORECAST)


def _cover(con):
    df = con.execute("SELECT * FROM gold_stock_cover").df()
    return df.set_index(["store_id", "product_id"])


# ---- US2: cover ----

def test_one_row_per_pair_all_on_the_latest_date(con):
    df = con.execute("SELECT * FROM gold_stock_cover").df()
    assert not df.duplicated(["store_id", "product_id"]).any()
    assert set(df["inventory_date"].astype(str)) == {"2026-11-30"}
    # S05/P001 has no forecast and S99/P001 has no inventory: both absent
    assert set(zip(df["store_id"], df["product_id"])) == {
        ("S01", "P001"), ("S01", "P002"), ("S02", "P001"), ("S02", "P003"), ("S03", "P005"), ("S04", "P010"),
    }


def test_cover_is_stock_over_average_daily_forecast(con):
    row = _cover(con).loc[("S01", "P001")]
    assert row["stock_on_hand"] == 30 and row["days_used"] == 7
    assert row["avg_daily_forecast"] == 10 and row["cover_days"] == 3.0
    assert not row["at_risk"]  # exactly at the threshold is not below it
    assert row["store_name"] == "Palermo" and row["product_name"] and row["category"]


def test_zero_forecast_gives_null_cover_and_no_risk(con):
    row = _cover(con).loc[("S02", "P003")]
    assert pd.isna(row["cover_days"]) and not row["at_risk"]


def test_zero_stock_with_positive_forecast_has_zero_cover_and_risk(con):
    row = _cover(con).loc[("S02", "P001")]
    assert row["cover_days"] == 0 and row["at_risk"]


def test_short_forecast_window_keeps_the_pair_with_fewer_days(con):
    row = _cover(con).loc[("S03", "P005")]
    assert row["days_used"] == 3 and row["avg_daily_forecast"] == 4 and row["cover_days"] == 2.0 and row["at_risk"]


def test_stale_inventory_uses_the_forecast_days_after_its_date():
    con = build_stock_cover_db(INVENTORY, FORECAST, last_inventory_date="2026-11-29")
    # The window is 11-30..12-06 and the forecast starts on 12-01, so six days are used and the pair stays
    row = _cover(con).loc[("S01", "P001")]
    assert str(row["inventory_date"])[:10] == "2026-11-29" and row["days_used"] == 6 and row["stock_on_hand"] == 99


# ---- US3: suggested order ----

def test_suggested_order_example(con):
    row = _cover(con).loc[("S01", "P002")]
    assert row["lead_time_demand"] == 40 and row["safety_stock"] == 10 and row["stock_on_hand"] == 20
    assert row["suggested_order_units"] == 30 and row["lead_time_days"] == 7


def test_no_order_when_stock_exceeds_demand_plus_safety(con):
    df = _cover(con)
    assert df.loc[("S04", "P010"), "suggested_order_units"] == 0
    assert df.loc[("S02", "P003"), "suggested_order_units"] == 0


def test_suggested_order_is_never_negative(con):
    assert (con.execute("SELECT MIN(suggested_order_units) FROM gold_stock_cover").fetchone()[0]) >= 0


# ---- US4: alert ----

def _alert_rows(con):
    query = "\n".join(split_notebook_statements(LOW_COVER_ALERT_SQL))
    return con.execute(adapt(query)).fetchall()


def test_alert_returns_pairs_below_the_threshold_lowest_cover_first(con):
    rows = _alert_rows(con)
    assert [(r[0], r[3]) for r in rows] == [("Unicenter", 0.0), ("La Plata Centro", 2.0)]


def test_alert_returns_the_product_whose_stock_was_lowered(con):
    con.execute("UPDATE silver_inventory SET closing_stock = 5 WHERE store_id = 'S04' AND product_id = 'P010' "
                "AND inventory_date = DATE '2026-11-30'")
    rows = _alert_rows(con)
    assert any(r[0] == "Nueva Cordoba" and r[2] == 5 for r in rows)


def test_alert_is_empty_when_stock_is_healthy(con):
    con.execute("UPDATE silver_inventory SET closing_stock = 1000 WHERE inventory_date = DATE '2026-11-30'")
    assert _alert_rows(con) == []


def test_threshold_and_horizon_literals_live_only_in_replenishment_params():
    statements = split_notebook_statements(STOCK_COVER_SQL)
    cover = next(s for s in statements if "VIEW workspace.retail_demo.gold_stock_cover" in s)
    alert = "\n".join(split_notebook_statements(LOW_COVER_ALERT_SQL))
    for text in (cover, alert):
        assert not re.search(r"(?<![\w.])[37](?![\w.])", text)
    params = next(s for s in statements if "replenishment_params" in s)
    assert "3 AS low_cover_threshold_days" in params


def test_changing_the_parameter_changes_the_alert(con):
    con.execute(
        "CREATE OR REPLACE VIEW replenishment_params AS SELECT 7 AS cover_horizon_days, 7 AS lead_time_days, "
        "5 AS low_cover_threshold_days"
    )
    names = {r[0] for r in _alert_rows(con)}
    assert "Palermo" in names  # S01/P001 has cover 3.0, now below 5


# ---- Shape check against the F4 forecast (plan D7) ----

def test_forecast_fixture_has_the_f4_columns():
    cols = pd.read_csv(FORECAST, nrows=1).columns.tolist()
    assert cols == ["store_id", "product_id", "sale_date", "forecast_units", "forecast_p10", "forecast_p90"]


def test_missing_p90_column_fails_loudly(tmp_path):
    bad = tmp_path / "forecast.csv"
    pd.read_csv(FORECAST).drop(columns=["forecast_p90"]).to_csv(bad, index=False)
    with pytest.raises(Exception, match="forecast_p90"):
        build_stock_cover_db(INVENTORY, bad)


# ---- US5: dashboard dataset 11 ----

def _dataset_11() -> str:
    text = DASHBOARD_SQL.read_text()
    block = text.split("-- Dataset 11: stock_cover", 1)[1]
    lines = [ln for ln in block.splitlines() if not ln.startswith("--")]
    return "\n".join(lines).split(";", 1)[0].strip()  # later datasets follow in the file


def test_dashboard_dataset_11_matches_an_independent_computation():
    con = build_stock_cover_db(ROOT / "data" / "inventory", FORECAST, inventory_dir=True)
    rows = con.execute(_dataset_11()).df()
    assert list(rows.columns) == [
        "store_name", "product_name", "category", "stock_on_hand", "cover_days", "days_used", "suggested_order_units", "at_risk",
    ]
    inventory = pd.concat(pd.read_csv(f) for f in sorted((ROOT / "data" / "inventory").glob("*.csv")))
    stock = inventory[inventory["inventory_date"] == "2026-11-30"].set_index(["store_id", "product_id"])["closing_stock"]
    forecast = pd.read_csv(FORECAST)
    window = forecast[(forecast["sale_date"] >= "2026-12-01") & (forecast["sale_date"] <= "2026-12-07")]
    avg = window.groupby(["store_id", "product_id"])["forecast_units"].mean()
    common = stock.index.intersection(avg.index)  # S99 has a forecast but no inventory; the other pairs have both
    expected = (stock[common] / avg[common].where(avg[common] > 0)).sort_values(na_position="last")
    assert len(rows) == len(expected) == 6
    assert rows["cover_days"].tolist() == pytest.approx(expected.tolist(), nan_ok=True)
    # NULL cover (zero forecast) is listed last, not mistaken for risk
    assert pd.isna(rows["cover_days"].iloc[-1]) and not rows["at_risk"].iloc[-1]
