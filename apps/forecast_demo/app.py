"""Screen of the prediction demo (F14b). Rules live in ``demo_service``; this file only shows them.

``FORECAST_ENDPOINT_URL=http://127.0.0.1:8077/invocations streamlit run apps/forecast_demo/app.py`` with the stand-in running.
The values are sent through the click callback, so what is asked is what was on screen.
"""
from __future__ import annotations

import csv
import datetime
from pathlib import Path

import streamlit as st

import demo_service
import demo_settings
import demo_sources

DATA = Path(__file__).resolve().parents[2] / "data"
DEFAULT_DAY = datetime.date(2026, 11, 24)


def names(file: str, key: str, label: str) -> dict:
    with open(DATA / file, newline="", encoding="utf-8") as handle:
        return {row[key]: row[label] for row in csv.DictReader(handle)}


def submit(settings) -> None:
    key = demo_service.Key(st.session_state["store"], st.session_state["product"], st.session_state["day"].isoformat())
    st.session_state["result"] = demo_service.predict(settings, key, demo_sources.invoke, demo_sources.read_row)


def show(result) -> None:
    key = result.key
    st.caption(f"Asked for store {key.store_id}, product {key.product_id}, day {key.sale_date}")
    if result.forecast is None:
        st.error(result.message)
        return
    if result.standin_warning:
        st.warning(result.standin_warning)
    point, interval = st.columns(2)
    point.metric("Point forecast", f"{result.forecast.units:.1f}")
    interval.metric("Range p10 to p90", f"{result.forecast.p10:.1f} to {result.forecast.p90:.1f}")
    st.caption("Forecast and range are units for the whole day of this product in this store.")
    st.markdown("**Feature row**")
    if result.row.values is None:
        st.info(f"The feature row is unavailable: {result.row.reason}.")
        return
    st.caption(result.row_label)
    st.dataframe([{"column": name, "value": "" if value is None else str(value)} for name, value in result.row.values.items()],
                 hide_index=True, width="stretch")


def main() -> None:
    st.set_page_config(page_title="Forecast for one day")
    st.title("Forecast for one day")
    try:
        settings = demo_settings.load(demo_settings.read_environment())
    except demo_settings.SettingsError as error:
        st.error(str(error))
        return
    stores = names("stores/stores.csv", "store_id", "store_name")
    products = names("products/products.csv", "product_id", "product_name")
    st.selectbox("Store", list(stores), key="store", format_func=lambda i: f"{i} {stores[i]}")
    st.selectbox("Product", list(products), key="product", format_func=lambda i: f"{i} {products[i]}")
    st.date_input("Day", value=DEFAULT_DAY, key="day")
    st.button("Forecast", on_click=submit, args=(settings,))
    if "result" in st.session_state:
        show(st.session_state["result"])


main()
