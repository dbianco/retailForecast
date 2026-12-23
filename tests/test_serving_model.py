"""F14: what the served model is logged with: the label frame and the looked-up feature names."""
import re
from pathlib import Path

import pandas as pd

from forecast_lib import FEATURES
from serving_lib import LABEL, LOOKUP_FEATURES, LOOKUP_KEY, label_frame

SRC = Path(__file__).resolve().parent.parent / "src"


def window():
    keys = [(s, p, d) for s in ("S01", "S02") for p in ("P001", "P002") for d in ("2026-11-02", "2026-11-01")]
    return pd.DataFrame(keys, columns=["store_id", "product_id", "feature_date"])


def test_label_frame_has_the_keys_and_one_dummy_label():
    frame = label_frame(window())
    assert list(frame.columns) == ["store_id", "product_id", "sale_date", LABEL]
    assert LOOKUP_KEY == ["store_id", "product_id", "sale_date"]
    assert set(frame[LABEL]) == {0.0}


def test_label_frame_has_one_row_per_store_and_product_at_the_first_date():
    frame = label_frame(window())
    assert len(frame) == 4 and not frame.duplicated(["store_id", "product_id"]).any()
    assert set(frame["sale_date"]) == {"2026-11-01"}


def test_looked_up_features_are_the_model_features_without_the_request_keys():
    assert LOOKUP_FEATURES == [name for name in FEATURES if name not in ("store_id", "product_id")]


def feature_table_ddl() -> str:
    sql = (SRC / "05c_apply_access.sql").read_text()
    start = sql.index("CREATE TABLE IF NOT EXISTS workspace.retail_demo.pos_forecast_features")
    return sql[start:sql.index(");", start)]


def test_the_lookup_key_matches_the_primary_key_by_position_and_type():
    # FeatureLookup joins the training frame to the table by position and type, not by name: sale_date takes the place of
    # feature_date, so the order of the two lists and the string type of every key column are what has to hold.
    ddl = feature_table_ddl()
    key = re.search(r"PRIMARY KEY \(([^)]*)\)", ddl).group(1).replace(" ", "").split(",")
    types = dict(re.findall(r"^\s+(\w+) (\w+)", ddl, re.M))
    assert key == ["store_id", "product_id", "feature_date"]
    assert len(LOOKUP_KEY) == len(key)
    frame = label_frame(window())
    for lookup, primary in zip(LOOKUP_KEY, key):
        assert types[primary] == "STRING"
        assert frame[lookup].map(type).eq(str).all(), f"{lookup} is not a string column in the label frame"
