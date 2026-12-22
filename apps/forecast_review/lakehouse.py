"""Lakehouse reads of the forecast review app, run on the SQL warehouse with the signed-in user's token.

The F7 row filters decide which rows come back, so this module holds no group logic. All values are bound parameters; only the
catalog and schema names, which come from the app's configuration and are validated, are part of the SQL text.
"""
from __future__ import annotations

import os
import re
import time
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from review_service import CategoryForecast, NotSignedIn, Store, Unavailable

IDENTIFIER = re.compile(r"^[A-Za-z0-9_]+$")
AUTHORIZATION_ERROR = re.compile(r"invalid access token|token (is )?expired|unauthorized|\b401\b", re.I)
FORECAST_CACHE_SECONDS = 60


def map_error(error: Exception) -> Exception:
    """An expired or rejected token asks for a reload; everything else is reported as unavailable."""
    if AUTHORIZATION_ERROR.search(str(error)):
        return NotSignedIn("Your session expired. Reload the page.")
    return Unavailable("The lakehouse is unavailable or waking up. Try again in a moment.")


def _one_decimal(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


class SqlLakehouse:
    """``connect`` returns a new DB-API connection whose cursor takes ``:name`` parameters."""

    def __init__(self, connect, catalog: str, schema: str):
        for name in (catalog, schema):
            if not IDENTIFIER.match(name):
                raise ValueError(f"not a valid catalog or schema name: {name!r}")
        self._connect = connect
        self._prefix = f"{catalog}.{schema}"

    def _query(self, sql: str, parameters: dict | None = None) -> list:
        try:
            with self._connect() as connection:
                with connection.cursor() as cursor:
                    cursor.execute(sql, parameters or {})
                    return [tuple(row) for row in cursor.fetchall()]
        except Exception as error:
            raise map_error(error) from error

    def current_user(self) -> str:
        return self._query("SELECT current_user()")[0][0]

    def visible_stores(self) -> list[Store]:
        rows = self._query(f"SELECT store_id, store_name, region FROM {self._prefix}.dim_store ORDER BY store_id")
        return [Store(*row) for row in rows]

    def reviewable_weeks(self, store_id: str) -> list[date]:
        rows = self._query(
            f"SELECT CAST(date_trunc('week', sale_date) AS DATE) AS week_start FROM {self._prefix}.gold_demand_forecast "
            "WHERE store_id = :store_id GROUP BY 1 HAVING count(DISTINCT sale_date) = 7 ORDER BY 1",
            {"store_id": store_id},
        )
        return [row[0] for row in rows]

    def week_forecast(self, store_id: str, week_start: date) -> list[CategoryForecast]:
        rows = self._query(
            "SELECT category, sum(forecast_units), sum(forecast_p10), sum(forecast_p90), sum(b2b_units), max(run_id) "
            f"FROM {self._prefix}.gold_demand_forecast "
            "WHERE store_id = :store_id AND sale_date BETWEEN :week_start AND :week_end "
            "GROUP BY category ORDER BY category",
            {"store_id": store_id, "week_start": week_start, "week_end": week_start + timedelta(days=6)},
        )
        return [CategoryForecast(category, _one_decimal(value), _one_decimal(low), _one_decimal(high), _one_decimal(b2b), run_id)
                for category, value, low, high, b2b, run_id in rows]


class CachedForecast:
    """Caches the forecast reads (not the user or the stores) of one session for a minute, keyed by user. For screen reads
    only: writes use the uncached repository."""

    def __init__(self, inner, cache: dict, user_name: str, clock=time.monotonic, seconds: int = FORECAST_CACHE_SECONDS):
        self._inner, self._cache, self._user, self._clock, self._seconds = inner, cache, user_name, clock, seconds

    def current_user(self) -> str:
        return self._inner.current_user()

    def visible_stores(self) -> list[Store]:
        return self._inner.visible_stores()

    def _cached(self, key: tuple, read):
        now = self._clock()
        key = (self._user, *key)
        entry = self._cache.get(key)
        if entry is None or now - entry[0] >= self._seconds:
            entry = self._cache[key] = (now, read())
        return entry[1]

    def reviewable_weeks(self, store_id: str) -> list[date]:
        return self._cached(("weeks", store_id), lambda: self._inner.reviewable_weeks(store_id))

    def week_forecast(self, store_id: str, week_start: date) -> list[CategoryForecast]:
        return self._cached(("forecast", store_id, week_start), lambda: self._inner.week_forecast(store_id, week_start))


def from_environment(user_token: str) -> SqlLakehouse:
    """The repository of the deployed app. The Databricks packages are imported on connect, so tests need none of them."""
    if not user_token:
        raise NotSignedIn("Sign in to use the app.")
    host = os.environ["DATABRICKS_HOST"].replace("https://", "").rstrip("/")
    http_path = f"/sql/1.0/warehouses/{os.environ['DATABRICKS_WAREHOUSE_ID']}"

    def connect():
        from databricks import sql

        return sql.connect(server_hostname=host, http_path=http_path, access_token=user_token)

    return SqlLakehouse(connect, os.environ.get("RETAIL_CATALOG", "workspace"), os.environ.get("RETAIL_SCHEMA", "retail_demo"))
