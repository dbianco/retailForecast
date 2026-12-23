"""The fixture read by the Java client tests must say what src/serving_lib.py does (research R7)."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import serving_lib
from forecast_lib import FEATURES

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "forecast_endpoint_contract.json"
FIRST, LAST = "2026-11-03", "2026-12-28"


class Constant:
    def __init__(self, value):
        self.value = value

    def predict(self, features):
        return np.full(len(features), self.value)


def looked_up(sale_date="2026-12-05", **overrides):
    row = {name: 1.0 for name in FEATURES}
    row.update(store_id="S04", product_id="P001", category="Beverages", region="Centro", store_format="Street",
               sale_date=sale_date)
    row.update(overrides)
    return pd.DataFrame([row])


def refusal(frame):
    with pytest.raises(serving_lib.RequestError) as error:
        serving_lib.check_request(frame, FIRST, LAST)
    return str(error.value)


def test_fixture_matches_serving_lib():
    fixture = json.loads(FIXTURE.read_text())
    request = {"dataframe_records": [dict(zip(serving_lib.REQUEST_FIELDS, ["S04", "P001", "2026-12-05"]))]}
    scored = serving_lib.score(looked_up(), Constant(12.34), Constant(7.0), Constant(18.5), FIRST, LAST)
    window = serving_lib.feature_window(
        looked_up().assign(sale_date=pd.Timestamp(FIRST)), "2026-11-30", "standin")
    assert list(window["feature_date"]) == [FIRST]

    assert fixture == {
        "first_date": FIRST,
        "last_date": LAST,
        "request": request,
        "response": {"predictions": scored.to_dict(orient="records")},
        "refusals": {
            "missing_field": refusal(looked_up().drop(columns="product_id")),
            "bad_date": refusal(looked_up(sale_date="05/12/2026")),
            "out_of_horizon": refusal(looked_up(sale_date="2027-01-15")),
            "no_features": refusal(looked_up(category=None)),
            "schema_differs": refusal(looked_up().drop(columns="lag_28")),
        },
    }


def test_window_dates_are_the_ones_serving_lib_builds():
    days = pd.date_range("2026-01-01", "2026-12-28")
    frame = pd.concat([looked_up().assign(sale_date=day) for day in days], ignore_index=True)
    window = serving_lib.feature_window(frame, "2026-11-30", "standin")
    assert (window["feature_date"].min(), window["feature_date"].max()) == (FIRST, LAST)
