"""The lakehouse SQL, run on a DuckDB stand-in of the warehouse that records every statement."""
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

import duckdb
import pytest
from fakes import WEEK, FakeChangeStore

from lakehouse import CachedForecast, SqlLakehouse, from_environment
from review_service import NotAllowed, NotSignedIn, ReviewService, Unavailable


class Warehouse:
    """A connection factory with the cursor shape of ``databricks.sql`` and ``:name`` parameters."""

    def __init__(self, stores=(("S04", "Nueva Cordoba", "Centro"),), days=14, user="planner@example.com", error=None):
        self.statements, self.error = [], error
        self.db = duckdb.connect(":memory:")
        self.db.execute("ATTACH ':memory:' AS workspace")
        self.db.execute("CREATE SCHEMA workspace.retail_demo")
        self.db.execute(f"CREATE MACRO session_user_name() AS '{user}'")
        self.db.execute("CREATE TABLE workspace.retail_demo.dim_store (store_id TEXT, store_name TEXT, region TEXT)")
        for store in stores:
            self.db.execute("INSERT INTO workspace.retail_demo.dim_store VALUES (?, ?, ?)", list(store))
        self.db.execute("CREATE TABLE workspace.retail_demo.gold_demand_forecast (store_id TEXT, product_id TEXT, "
                        "category TEXT, sale_date DATE, forecast_units DOUBLE, forecast_p10 DOUBLE, forecast_p90 DOUBLE, "
                        "b2b_units DOUBLE, run_id TEXT)")
        for offset in range(days):
            day = WEEK + timedelta(days=offset)
            for product in ("P1", "P2"):
                self.db.execute("INSERT INTO workspace.retail_demo.gold_demand_forecast VALUES "
                                "('S04', ?, 'Bebidas', ?, 1.1, 0.5, 2.0, 0.3, 'run-1')", [product, day])

    def __call__(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return Cursor(self)


class Cursor:
    def __init__(self, warehouse):
        self.warehouse, self.rows = warehouse, []

    __enter__ = Warehouse.__enter__
    __exit__ = Warehouse.__exit__

    def execute(self, sql, parameters):
        if self.warehouse.error:
            raise self.warehouse.error
        self.warehouse.statements.append((sql, parameters))
        adapted = sql.replace("current_user()", "session_user_name()")
        adapted = re.sub(r"(?<!:):(\w+)", r"$\1", adapted)
        rows = self.warehouse.db.execute(adapted, parameters or None).fetchall()
        self.rows = [tuple(v.date() if isinstance(v, datetime) else v for v in row) for row in rows]

    def fetchall(self):
        return self.rows


def repository(**options):
    warehouse = Warehouse(**options)
    return SqlLakehouse(warehouse, "workspace", "retail_demo"), warehouse


def test_user_and_stores_come_from_the_session():
    lakehouse, _ = repository()
    assert lakehouse.current_user() == "planner@example.com"
    assert [(s.store_id, s.region) for s in lakehouse.visible_stores()] == [("S04", "Centro")]


def test_only_weeks_with_seven_days_are_reviewable():
    lakehouse, _ = repository(days=17)
    assert lakehouse.reviewable_weeks("S04") == [date(2026, 1, 5), date(2026, 1, 12)]
    assert repository(days=6)[0].reviewable_weeks("S04") == []
    assert repository(days=0)[0].reviewable_weeks("S04") == []


def test_a_week_is_the_sum_of_the_daily_values_by_category():
    lakehouse, warehouse = repository()
    [line] = lakehouse.week_forecast("S04", WEEK)
    assert (line.category, line.run_id) == ("Bebidas", "run-1")
    assert (line.model_value, line.low, line.high, line.b2b_units) == (
        Decimal("15.4"), Decimal("7.0"), Decimal("28.0"), Decimal("4.2"))
    assert "dim_product" not in " ".join(sql for sql, _ in warehouse.statements)


def test_values_are_bound_parameters():
    lakehouse, warehouse = repository()
    hostile = "S04' OR '1'='1"
    assert lakehouse.week_forecast(hostile, WEEK) == [] and lakehouse.reviewable_weeks(hostile) == []
    for sql, parameters in warehouse.statements:
        assert hostile not in sql and parameters["store_id"] == hostile


def test_a_user_with_no_store_queries_no_other_table():
    lakehouse, warehouse = repository(stores=())
    service = ReviewService(lakehouse, FakeChangeStore())
    user = service.resolve_user()
    assert service.list_stores(user) == []
    with pytest.raises(NotAllowed):
        service.list_weeks(user, "S04")
    assert [sql for sql, _ in warehouse.statements if "gold_demand_forecast" in sql] == []


@pytest.mark.parametrize("error, expected", [
    (RuntimeError("Invalid access token"), NotSignedIn),
    (RuntimeError("HTTP 401 from the server"), NotSignedIn),
    (RuntimeError("warehouse is starting"), Unavailable),
])
def test_errors_are_mapped(error, expected):
    lakehouse, _ = repository(error=error)
    with pytest.raises(expected):
        lakehouse.current_user()


def test_catalog_and_schema_names_are_validated():
    with pytest.raises(ValueError):
        SqlLakehouse(None, "workspace; DROP", "retail_demo")


def test_forecast_reads_are_cached_per_user_for_a_minute():
    lakehouse, warehouse = repository()
    cache, now = {}, [0.0]

    def cached(user):
        return CachedForecast(lakehouse, cache, user, clock=lambda: now[0])

    def forecast_queries():
        return sum("gold_demand_forecast" in sql for sql, _ in warehouse.statements)

    for _ in range(2):
        cached("a").reviewable_weeks("S04")
        cached("a").week_forecast("S04", WEEK)
    assert forecast_queries() == 2
    cached("b").reviewable_weeks("S04")
    now[0] = 60.0
    cached("a").reviewable_weeks("S04")
    assert forecast_queries() == 4
    assert cached("a").current_user() == "planner@example.com" and cached("a").visible_stores()
    assert cached("a").current_user() and sum("current_user" in sql for sql, _ in warehouse.statements) == 2


def test_the_deployed_repository_needs_a_user_token(monkeypatch):
    with pytest.raises(NotSignedIn):
        from_environment("")
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.cloud.databricks.com")
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "abc")
    assert isinstance(from_environment("token"), SqlLakehouse)
