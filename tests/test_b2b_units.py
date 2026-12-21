"""B2B contracts as known future demand: the contract-to-units rule, price, quality reasons, product split, forecast columns."""
import numpy as np
import pandas as pd
import pytest

from forecast_lib import (
    append_b2b_columns,
    b2b_daily_units,
    category_avg_price,
    classify_contracts,
    contract_quality,
    split_to_products,
)

PRICE = pd.Series({"Dairy": 2.0, "Snacks": 4.0}, name="avg_price")


def contract(store="S04", category="Dairy", value=6000.0, start="2026-12-01", **extra):
    return {"opportunity_id": extra.pop("opportunity_id", 1), "store_id": store, "category": category, "monthly_value": value,
            "start_date": start, "usable": True, "unusable_reason": None, "start_date_source": "field", **extra}


def frame(*rows):
    return pd.DataFrame(list(rows))


def units(contracts, days, price=PRICE):
    out = b2b_daily_units(contracts, price, pd.to_datetime(days))
    return {(r.store_id, r.category, r.sale_date.strftime("%Y-%m-%d")): r.b2b_units for r in out.itertuples()}


# ---- US2: the rule, by hand (monthly_value / avg_price / days_in_month) ----

@pytest.mark.parametrize("day, month_days", [("2026-02-10", 28), ("2028-02-10", 29), ("2026-04-10", 30), ("2026-12-10", 31)])
def test_daily_units_use_the_length_of_the_month(day, month_days):
    got = units(frame(contract(value=6000.0, start="2026-01-01")), [day])
    assert got[("S04", "Dairy", day)] == pytest.approx(6000.0 / 2.0 / month_days)


def test_worked_example_from_the_readme():
    # USD 3,100 a month in a category averaging USD 2.50 a unit, in a 31-day month: 40 units a day
    got = units(frame(contract(value=3100.0, start="2026-12-01")), ["2026-12-05"], pd.Series({"Dairy": 2.5}))
    assert got[("S04", "Dairy", "2026-12-05")] == pytest.approx(40.0)


def test_days_before_the_start_date_give_no_units_and_the_start_day_counts():
    got = units(frame(contract(start="2026-12-15")), ["2026-12-14", "2026-12-15", "2026-12-16"])
    assert ("S04", "Dairy", "2026-12-14") not in got
    assert got[("S04", "Dairy", "2026-12-15")] == pytest.approx(6000 / 2 / 31)
    assert got[("S04", "Dairy", "2026-12-16")] == pytest.approx(6000 / 2 / 31)


def test_mid_month_start_gives_full_daily_units_from_that_day_not_a_prorated_month():
    got = units(frame(contract(start="2026-12-20")), ["2026-12-20"])
    assert got[("S04", "Dairy", "2026-12-20")] == pytest.approx(6000 / 2 / 31)


def test_a_span_across_a_month_boundary_uses_each_days_own_month_length():
    got = units(frame(contract(start="2026-11-29")), ["2026-11-30", "2026-12-01"])
    assert got[("S04", "Dairy", "2026-11-30")] == pytest.approx(6000 / 2 / 30)
    assert got[("S04", "Dairy", "2026-12-01")] == pytest.approx(6000 / 2 / 31)


def test_several_contracts_of_one_store_category_and_day_add_up():
    two = frame(contract(opportunity_id=1, value=6000.0), contract(opportunity_id=2, value=3000.0))
    out = b2b_daily_units(two, PRICE, pd.to_datetime(["2026-12-10"]))
    assert out["b2b_units"].iloc[0] == pytest.approx(9000 / 2 / 31)
    assert out["contract_count"].iloc[0] == 2


def test_different_stores_and_categories_stay_separate():
    rows = frame(contract(store="S04"), contract(store="S05", opportunity_id=2), contract(category="Snacks", opportunity_id=3))
    assert len(b2b_daily_units(rows, PRICE, pd.to_datetime(["2026-12-10"]))) == 3


def test_units_are_never_negative_and_no_contract_means_no_rows():
    out = b2b_daily_units(frame(contract()), PRICE, pd.to_datetime(["2026-12-10", "2026-12-11"]))
    assert (out["b2b_units"] >= 0).all()
    empty = b2b_daily_units(frame(contract(usable=False, unusable_reason="no_store")), PRICE, pd.to_datetime(["2026-12-10"]))
    assert empty.empty and list(empty.columns) == ["store_id", "category", "sale_date", "b2b_units", "contract_count"]


# ---- US2: average price of a category ----

def sales_rows():
    return pd.DataFrame({
        "sale_date": pd.to_datetime(["2026-11-30", "2026-11-29", "2026-11-28", "2026-05-01"]),
        "category": ["Dairy", "Dairy", "Snacks", "Snacks"],
        "units_sold": [10, 30, 5, 100],
        "net_revenue": [30.0, 60.0, 10.0, 1000.0],
    })


PRODUCTS = pd.DataFrame({"category": ["Dairy", "Snacks", "Snacks", "Household"], "unit_price": [9.0, 3.0, 5.0, 7.0]})


def test_average_price_is_units_weighted_net_price_of_the_last_90_days():
    price = category_avg_price(sales_rows(), PRODUCTS, as_of="2026-11-30")
    assert price["Dairy"] == pytest.approx(90.0 / 40)         # not the mean of 3.0 and 2.0 per row
    assert price["Snacks"] == pytest.approx(10.0 / 5)         # the May row is outside the window


def test_category_without_recent_sales_falls_back_to_the_mean_list_price():
    price = category_avg_price(sales_rows(), PRODUCTS, as_of="2026-11-30")
    assert price["Household"] == pytest.approx(7.0)
    assert category_avg_price(sales_rows().iloc[:0], PRODUCTS, as_of="2026-11-30")["Snacks"] == pytest.approx(4.0)


def test_category_with_neither_has_no_price():
    assert "Beverages" not in category_avg_price(sales_rows(), PRODUCTS, as_of="2026-11-30").index


# ---- US2: unusable contracts and data-quality counts ----

BLOCKING = ["no_store", "no_category", "non_positive_value", "no_start_date_and_no_close_date", "multiple_store_tags",
            "multiple_category_tags"]


@pytest.mark.parametrize("reason", BLOCKING)
def test_each_pipeline_reason_gives_zero_units(reason):
    rows = frame(contract(usable=False, unusable_reason=reason))
    assert units(rows, ["2026-12-10"]) == {}
    assert classify_contracts(rows, PRICE)["reason"].iloc[0] == reason


def test_a_category_without_a_price_is_blocked_with_no_price():
    rows = frame(contract(category="Beverages"))
    assert units(rows, ["2026-12-10"]) == {}
    assert classify_contracts(rows, PRICE)["reason"].iloc[0] == "no_price"


def test_pipeline_reason_wins_over_no_price():
    rows = frame(contract(category="Beverages", usable=False, unusable_reason="no_store"))
    assert classify_contracts(rows, PRICE)["reason"].iloc[0] == "no_store"


def test_start_date_fallback_still_contributes_units_and_is_counted():
    rows = frame(contract(start="2026-12-05", start_date_source="close_date"))
    assert units(rows, ["2026-12-10"])[("S04", "Dairy", "2026-12-10")] == pytest.approx(6000 / 2 / 31)
    quality = contract_quality(classify_contracts(rows, PRICE)).set_index("reason")["contracts"]
    assert quality["start_date_fallback"] == 1
    assert quality.drop("start_date_fallback").sum() == 0


def test_reasons_are_counted_with_every_reason_listed():
    rows = frame(
        contract(opportunity_id=1),
        contract(opportunity_id=2, usable=False, unusable_reason="no_category"),
        contract(opportunity_id=3, usable=False, unusable_reason="no_category"),
        contract(opportunity_id=4, category="Beverages"),
        contract(opportunity_id=5, start_date_source="close_date"),
    )
    quality = contract_quality(classify_contracts(rows, PRICE))
    counts = dict(zip(quality["reason"], quality["contracts"]))
    assert counts["no_category"] == 2 and counts["no_price"] == 1 and counts["start_date_fallback"] == 1
    assert counts["no_store"] == 0
    assert set(counts) == {"no_store", "no_category", "no_price", "non_positive_value", "no_start_date_and_no_close_date",
                           "multiple_store_tags", "multiple_category_tags", "start_date_fallback"}


def test_missing_start_date_in_the_frame_is_blocked_not_a_crash():
    rows = frame(contract(start=None))
    assert classify_contracts(rows, PRICE)["reason"].iloc[0] == "no_start_date_and_no_close_date"


# ---- US1: split to products ----

STORES = pd.DataFrame({"store_id": ["S04", "S05"]})
CATALOG = pd.DataFrame({"product_id": ["P1", "P2", "P3"], "category": ["Dairy", "Dairy", "Snacks"]})


def history():
    return pd.DataFrame({
        "sale_date": pd.to_datetime(["2026-11-20"] * 3 + ["2026-11-21"] + ["2026-01-01"]),
        "store_id": ["S04", "S04", "S05", "S05", "S04"],
        "product_id": ["P1", "P2", "P1", "P1", "P2"],
        "units_sold": [30, 10, 5, 5, 999],      # the January row is outside the 90 days
    })


def known(store="S04", category="Dairy", total=8.0, day="2026-12-10"):
    return pd.DataFrame({"store_id": [store], "category": [category], "sale_date": pd.to_datetime([day]),
                         "b2b_units": [total], "contract_count": [1]})


def test_split_uses_the_stores_mix_over_the_last_90_days():
    out = split_to_products(known(), history(), STORES, CATALOG, as_of="2026-11-30").set_index("product_id")["b2b_units"]
    assert out["P1"] == pytest.approx(6.0) and out["P2"] == pytest.approx(2.0)


def test_split_falls_back_to_the_chain_mix_for_a_store_without_sales_in_the_category():
    hist = history()[history()["store_id"] == "S05"]
    out = split_to_products(known(store="S04"), hist, STORES, CATALOG, as_of="2026-11-30").set_index("product_id")["b2b_units"]
    assert out["P1"] == pytest.approx(8.0) and out["P2"] == pytest.approx(0.0)


def test_split_is_equal_when_the_category_has_no_sales_anywhere():
    out = split_to_products(known(), history().iloc[:0], STORES, CATALOG, as_of="2026-11-30").set_index("product_id")["b2b_units"]
    assert out["P1"] == pytest.approx(4.0) and out["P2"] == pytest.approx(4.0)


def test_split_rows_add_back_to_the_category_figure_and_only_hold_the_categorys_products():
    out = split_to_products(known(total=7.3), history(), STORES, CATALOG, as_of="2026-11-30")
    assert out["b2b_units"].sum() == pytest.approx(7.3)
    assert set(out["product_id"]) == {"P1", "P2"}


def test_split_of_no_known_units_is_empty():
    assert split_to_products(known().iloc[:0], history(), STORES, CATALOG).empty


# ---- US1: appended columns ----

def retail_forecast():
    rows = [("S04", "P1", "2026-12-10", 10.0, 6.0, 15.0), ("S04", "P2", "2026-12-10", 3.3, 1.0, 5.0),
            ("S05", "P1", "2026-12-10", 4.0, 2.0, 7.0), ("S04", "P1", "2026-12-09", 9.0, 5.0, 13.0)]
    df = pd.DataFrame(rows, columns=["store_id", "product_id", "sale_date", "forecast_units", "forecast_p10", "forecast_p90"])
    df["sale_date"] = pd.to_datetime(df["sale_date"]).dt.date
    df["model_version"] = 3
    return df


def product_units():
    return pd.DataFrame({"store_id": ["S04", "S04"], "product_id": ["P1", "P2"], "category": ["Dairy", "Dairy"],
                         "sale_date": pd.to_datetime(["2026-12-10"] * 2), "b2b_units": [6.04, 1.96]})


def test_new_columns_hold_b2b_units_and_the_total():
    out = append_b2b_columns(retail_forecast(), product_units())
    row = out[(out["store_id"] == "S04") & (out["product_id"] == "P1") & (out["sale_date"].astype(str) == "2026-12-10")].iloc[0]
    assert row["b2b_units"] == 6.0 and row["forecast_total"] == 16.0
    assert (out["b2b_units"] >= 0).all()


def test_rows_without_contracts_get_zero_and_total_equals_the_retail_forecast():
    out = append_b2b_columns(retail_forecast(), product_units())
    free = out[(out["store_id"] == "S05") | (out["sale_date"].astype(str) == "2026-12-09")]
    assert (free["b2b_units"] == 0.0).all() and (free["forecast_total"] == free["forecast_units"]).all()


def test_existing_columns_are_untouched_and_the_interval_still_holds():
    before = retail_forecast()
    out = append_b2b_columns(before, product_units())
    pd.testing.assert_frame_equal(out[list(before.columns)], before)
    assert ((out["forecast_p10"] >= 0) & (out["forecast_p10"] <= out["forecast_units"])
            & (out["forecast_units"] <= out["forecast_p90"])).all()


def test_b2b_units_have_one_decimal_and_no_known_units_gives_zeros():
    out = append_b2b_columns(retail_forecast(), product_units())
    assert np.allclose(out["b2b_units"], out["b2b_units"].round(1))
    assert (append_b2b_columns(retail_forecast(), product_units().iloc[:0])["b2b_units"] == 0).all()


# ---- US1 acceptance (SC-001): a contract starting in the window raises the category total by 90% to 110% of its units ----

def test_contract_starting_in_the_window_raises_the_category_total_from_the_start_date_only():
    days = pd.date_range("2026-12-01", periods=28)
    stores = pd.DataFrame({"store_id": ["S04", "S05"]})
    hist = history()
    index = pd.MultiIndex.from_product([days, ["S04", "S05"], ["P1", "P2"]], names=["sale_date", "store_id", "product_id"])
    grid = index.to_frame(index=False)
    grid["forecast_units"] = 5.0
    grid["forecast_p10"], grid["forecast_p90"] = 2.0, 9.0
    grid["sale_date"] = grid["sale_date"].dt.date

    without = append_b2b_columns(grid, pd.DataFrame(columns=["store_id", "product_id", "sale_date", "b2b_units"]))
    contracts = frame(contract(value=3100.0, start="2026-12-10"))
    prices = pd.Series({"Dairy": 2.5})
    category_units = b2b_daily_units(contracts, prices, days)
    with_b2b = append_b2b_columns(grid, split_to_products(category_units, hist, stores, CATALOG, as_of="2026-11-30"))

    daily = 3100.0 / 2.5 / 31
    total_gain = (with_b2b.groupby("sale_date")["forecast_total"].sum() - without.groupby("sale_date")["forecast_total"].sum())
    start = pd.Timestamp("2026-12-10").date()
    for day, gain in total_gain.items():
        if day < start:
            assert gain == 0
        else:
            assert 0.9 * daily <= gain <= 1.1 * daily, day
    other_store = with_b2b[with_b2b["store_id"] == "S05"]
    assert (other_store["b2b_units"] == 0).all()
