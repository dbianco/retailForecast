"""The stand-in endpoint (contracts/forecast-endpoint.md, "Stand-in only")."""
import threading

import pytest
import requests

import standin


@pytest.fixture(scope="module")
def window():
    return standin.build_window()


@pytest.fixture(scope="module")
def url(window):
    server = standin.make_server(window, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    assert server.server_address[0] == "127.0.0.1"
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def record(store="S04", product="P001", sale_date="2026-12-05"):
    return {"store_id": store, "product_id": product, "sale_date": sale_date}


def invoke(url, records):
    return requests.post(f"{url}/invocations", json={"dataframe_records": records}, timeout=30)


def assert_refused(reply, text):
    assert reply.status_code == 400
    assert reply.json()["error_code"] == "INVALID_PARAMETER_VALUE"
    assert text in reply.json()["message"]


def test_health_gives_the_window(url):
    assert requests.get(f"{url}/health", timeout=30).json() == {"first_date": "2026-11-03", "last_date": "2026-12-28"}


def test_answers_in_request_order(url):
    records = [record("S04", "P001"), record("S01", "P002", "2026-11-03"), record("S04", "P001")]
    reply = invoke(url, records)
    assert reply.status_code == 200
    predictions = reply.json()["predictions"]
    assert len(predictions) == 3 and predictions[0] == predictions[2]
    for index, item in enumerate(records):
        assert invoke(url, [item]).json()["predictions"] == [predictions[index]]
    for prediction in predictions:
        assert set(prediction) == {"forecast_units", "p10", "p90"}
        assert 0 <= prediction["p10"] <= prediction["forecast_units"] <= prediction["p90"]


def test_refusals_carry_the_serving_lib_text(url):
    assert_refused(invoke(url, [record(sale_date="2027-01-15")]), "feature date out of horizon")
    assert_refused(invoke(url, [record(), record(sale_date="2026-11-02")]), "feature date out of horizon")
    assert_refused(invoke(url, [record(store="S99")]), "no features for store_id, product_id, sale_date")
    assert_refused(invoke(url, [record(sale_date="5 December")]), "sale_date must be YYYY-MM-DD")
    assert_refused(invoke(url, [{"store_id": "S04", "sale_date": "2026-12-05"}]), "missing field: product_id")
    assert_refused(invoke(url, [record(), record(product=None)]), "missing field: product_id")


def test_refuses_bad_bodies(url):
    assert_refused(invoke(url, []), "dataframe_records")
    assert_refused(requests.post(f"{url}/invocations", data=b"not json", timeout=30), "dataframe_records")
    assert_refused(requests.post(f"{url}/invocations", json=[1], timeout=30), "dataframe_records")
    assert_refused(invoke(url, [record()] * 20_000), "too large")


def test_feature_row(url):
    found = requests.get(f"{url}/feature-row", params=record(), timeout=30)
    assert found.status_code == 200
    row = found.json()
    assert (row["store_id"], row["product_id"], row["feature_date"], row["build_id"]) == (
        "S04", "P001", "2026-12-05", "standin")
    assert row["last_sales_date"] == "2026-11-30"
    missing = requests.get(f"{url}/feature-row", params=record(sale_date="2027-01-15"), timeout=30)
    assert missing.status_code == 404
    assert requests.get(f"{url}/elsewhere", timeout=30).status_code == 404
    assert requests.post(f"{url}/elsewhere", json={}, timeout=30).status_code == 404


def test_empty_values_are_null(window):
    gapped = window.head(1).copy()
    gapped["lag_364"] = float("nan")
    first = gapped.iloc[0]
    row = standin.feature_row(gapped, first["store_id"], first["product_id"], first["feature_date"])
    assert row["lag_364"] is None and row["lag_28"] is not None


def test_point_model_is_zero_without_history():
    import pandas as pd

    frame = pd.DataFrame({f"lag_{lag}": [float("nan")] for lag in (28, 35, 42, 49)})
    assert standin.RuleModel(1.0).predict(frame).tolist() == [0.0]
