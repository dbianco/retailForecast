from unittest.mock import Mock
import pandas as pd
import numpy as np
import forecast_lib as f
from odoo_writeback import sync


def test_writeback():
    client = Mock()
    tags = [
        dict(id=i, name="Health: " + v)
        for i, v in enumerate(["high", "medium", "low"], 1)
    ]
    client.search_read.side_effect = [
        tags,
        [dict(category_id=[3, 99])],
        tags,
        [dict(category_id=[3, 99])],
        tags,
        [dict(category_id=[1, 99])],
    ]
    assert sync(client, [(12, "high")])["planned"] == 1
    client.call.assert_not_called()
    assert sync(client, [(12, "high")], False)["updated"] == 1
    client.call.assert_called_once_with(
        "res.partner", "write", ids=[12], vals={"category_id": [[3, 3, 0], [4, 1, 0]]}
    )
    assert sync(client, [(12, "high")], False)["unchanged"] == 1
    assert client.call.call_count == 1


def test_contract_start_and_information_cutoff():
    rows = pd.DataFrame(
        dict(
            store_id=["a", "a", "b"],
            category="milk",
            sale_date=pd.to_datetime(["2024-02-01", "2024-02-02", "2024-02-02"]),
        )
    )
    products = pd.DataFrame(dict(unit_price=[2, 3], category="milk"))
    contracts = pd.DataFrame(
        [
            dict(
                store_id="a",
                category="milk",
                start_date="2024-02-02",
                known_date="2024-01-31",
                expected_revenue=290,
            )
        ]
    )
    assert list(f.contract_units(rows, contracts, products, "2024-01-31")) == [0, 2, 0]
    assert not f.contract_units(rows, contracts, products, "2024-01-30").any()


def test_crossed_bounds(monkeypatch):
    monkeypatch.setattr(f, "model_input", lambda x: x)
    models = {k: Mock() for k in ["p10", "p90"]}
    models["p10"].predict.return_value = np.array([20, -1])
    models["p90"].predict.return_value = np.array([1, 5])
    lo, hi = f.predict_bounds(models, None, np.array([10, 3]))
    assert list(lo) == [10, 0] and list(hi) == [10, 5]


def test_dashboard_contract():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    dash = json.loads((root / "src/dashboards/retail.lvdash.json").read_text())
    names = {item["name"] for item in dash["datasets"]}
    assert len(names) == 10
    assert names == {
        item["widget"]["queries"][0]["query"]["datasetName"]
        for page in dash["pages"]
        for item in page["layout"]
    }
    assert all(
        "workspace.retail_demo." not in "".join(d["queryLines"])
        for d in dash["datasets"]
    )
