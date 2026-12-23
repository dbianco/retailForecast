"""Local stand-in of the F14 forecast endpoint (F14b). It listens on 127.0.0.1 only and checks no token.

Request checks, window, rounding, clipping and refusal texts are the served model's own code (``src/serving_lib.py``); only
the three models are replaced by a rule on the committed sample data, so no number here is the champion's.
``python apps/forecast_demo/standin.py`` (port ``STANDIN_PORT``, default 8077).
"""
from __future__ import annotations

import json
import logging
import math
import os
import sys
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

import serving_lib  # noqa: E402
from forecast_lib import add_features, build_panel  # noqa: E402

LOG = logging.getLogger("standin")
HOST = "127.0.0.1"
DEFAULT_PORT = 8077
MAX_BODY_BYTES = 1024 * 1024
POINT_LAGS = ["lag_28", "lag_35", "lag_42", "lag_49"]


class RuleModel:
    """``factor`` times the mean of the same weekday four to seven weeks back; 0 when there is no history."""

    def __init__(self, factor: float):
        self.factor = factor

    def predict(self, features: pd.DataFrame):
        return (features[POINT_LAGS].astype(float).mean(axis=1).fillna(0.0) * self.factor).to_numpy()


MODELS = (RuleModel(1.0), RuleModel(0.6), RuleModel(1.4))


def build_window(data_dir: Path = ROOT / "data") -> pd.DataFrame:
    """The 56-day ``pos_forecast_features`` window built from the committed sample data."""
    data_dir = Path(data_dir)
    sales = pd.concat([pd.read_csv(path) for path in sorted((data_dir / "sales").glob("sales_*.csv"))], ignore_index=True)
    # The rows the pipeline's expectations drop.
    sales = sales[sales["store_id"].notna() & sales["sale_date"].notna() & (sales["units_sold"] >= 0)]
    panel = build_panel(sales, pd.read_csv(data_dir / "stores" / "stores.csv"),
                        pd.read_csv(data_dir / "products" / "products.csv"),
                        pd.read_csv(data_dir / "promotions" / "promotions.csv"))
    return serving_lib.feature_window(add_features(panel), sales["sale_date"].max(), "standin")


def window_dates(window: pd.DataFrame) -> tuple[str, str]:
    return window["feature_date"].min(), window["feature_date"].max()


def score_records(window: pd.DataFrame, records: list) -> list:
    """Predictions in request order; raises :class:`serving_lib.RequestError` as the served model does."""
    first, last = window_dates(window)
    request = pd.DataFrame.from_records(records)
    if any(field not in request.columns or request[field].isna().any() for field in serving_lib.REQUEST_FIELDS):
        serving_lib.check_request(request, first, last)  # raises "missing field: ..."
    request = request[serving_lib.REQUEST_FIELDS].astype(object)
    request[["store_id", "product_id"]] = request[["store_id", "product_id"]].astype(str)
    rows = window.rename(columns={"feature_date": "sale_date"}).astype({"sale_date": object})
    looked_up = request.merge(rows, how="left", on=serving_lib.REQUEST_FIELDS)
    return serving_lib.score(looked_up, *MODELS, first, last).to_dict(orient="records")


def _plain(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, date):
        return value.isoformat()
    return value.item() if hasattr(value, "item") else value


def feature_row(window: pd.DataFrame, store_id: str, product_id: str, sale_date: str) -> dict | None:
    found = window[(window["store_id"] == store_id) & (window["product_id"] == product_id)
                   & (window["feature_date"] == sale_date)]
    if found.empty:
        return None
    return {name: _plain(value) for name, value in found.iloc[0].items()}


def _handler(window: pd.DataFrame):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            LOG.debug(format, *args)

        def _reply(self, status: int, body: dict) -> None:
            content = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def _refuse(self, message: str) -> None:
            self._reply(400, {"error_code": "INVALID_PARAMETER_VALUE", "message": message})

        def do_GET(self):
            parts = urlsplit(self.path)
            if parts.path == "/health":
                first, last = window_dates(window)
                self._reply(200, {"first_date": first, "last_date": last})
                return
            if parts.path == "/feature-row":
                query = {name: values[0] for name, values in parse_qs(parts.query).items()}
                row = feature_row(window, *(query.get(name, "") for name in serving_lib.REQUEST_FIELDS))
                if row is not None:
                    self._reply(200, row)
                    return
            self._reply(404, {"message": "not found"})

        def do_POST(self):
            try:
                length = max(0, int(self.headers.get("Content-Length") or 0))
            except ValueError:
                length = 0
            if length > MAX_BODY_BYTES:
                remaining = length
                while remaining > 0:  # read it all, or the client sees a reset instead of the answer
                    chunk = self.rfile.read(min(remaining, 65536))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                self._refuse("the request body is too large")
                return
            body = self.rfile.read(length)
            if urlsplit(self.path).path != "/invocations":
                self._reply(404, {"message": "not found"})
                return
            try:
                records = json.loads(body)["dataframe_records"]
                if not isinstance(records, list) or not records or not all(isinstance(r, dict) for r in records):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                self._refuse("the body must be a JSON object with a non-empty dataframe_records list")
                return
            try:
                self._reply(200, {"predictions": score_records(window, records)})
            except serving_lib.RequestError as error:
                self._refuse(str(error))

    return Handler


def make_server(window: pd.DataFrame, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((HOST, port), _handler(window))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    port = int(os.environ.get("STANDIN_PORT") or DEFAULT_PORT)
    window = build_window()
    server = make_server(window, port)
    LOG.info("Stand-in (not the champion model) on http://%s:%d/invocations, days %s to %s", HOST, port, *window_dates(window))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
