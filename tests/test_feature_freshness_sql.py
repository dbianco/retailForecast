"""F14: ``v_feature_freshness`` as declared in ``05c_apply_access.sql``, run in DuckDB over stub tables."""
from datetime import date, datetime

import pytest
from sql_harness import APPLY_ACCESS_SQL, _new_workspace, adapt, split_notebook_statements

VIEW = "workspace.retail_demo.v_feature_freshness"
DAY1, DAY2 = date(2026, 11, 28), date(2026, 11, 30)


def at(hour):
    return datetime(2026, 12, 1, hour)


def view_row(sales_until=DAY1, builds=(), publishes=(), deploys=()):
    """``builds``: (build_id, built_at); ``publishes``: (build_id, last_sales_date, published_at);
    ``deploys``: (build_id, action, deployed_at)."""
    db = _new_workspace()
    db.execute("CREATE TABLE silver_sales (sale_date DATE)")
    db.execute("INSERT INTO silver_sales VALUES (?), (?)", [DAY1, sales_until])
    db.execute("CREATE TABLE feature_build_log (build_id VARCHAR, built_at TIMESTAMP)")
    db.execute("CREATE TABLE feature_publish_log (build_id VARCHAR, last_sales_date DATE, published_at TIMESTAMP)")
    db.execute("CREATE TABLE feature_deploy_log (build_id VARCHAR, action VARCHAR, deployed_at TIMESTAMP)")
    for table, rows in (("feature_build_log", builds), ("feature_publish_log", publishes), ("feature_deploy_log", deploys)):
        for row in rows:
            db.execute(f"INSERT INTO {table} VALUES ({', '.join('?' * len(row))})", list(row))
    statement = next(s for s in split_notebook_statements(APPLY_ACCESS_SQL) if s.startswith(f"CREATE OR REPLACE VIEW {VIEW} "))
    db.execute(adapt(statement))
    rows = db.execute(f"SELECT * FROM {VIEW}").df().to_dict("records")
    assert len(rows) == 1
    return {k: (None if str(v) in ("NaT", "nan", "<NA>", "None") else v) for k, v in rows[0].items()}


def as_date(value):
    return value if value is None else date(value.year, value.month, value.day)


FIRST = dict(builds=[("b1", at(1))], publishes=[("b1", DAY1, at(2))], deploys=[("b1", "updated", at(3))])


def test_never_published():
    row = view_row(builds=[("b1", at(1)), ("b2", at(4))])
    assert row["online_sales_date"] is None and as_date(row["offline_sales_date"]) == DAY1 and row["lag_days"] is None
    assert row["unpublished_builds"] == 2 and row["endpoint_build_id"] is None
    assert not row["endpoint_matches_online"] and not row["is_current"]


def test_current_after_an_update():
    row = view_row(**FIRST)
    assert as_date(row["online_sales_date"]) == DAY1 and row["lag_days"] == 0 and row["unpublished_builds"] == 0
    assert row["endpoint_build_id"] == "b1" and row["endpoint_matches_online"] and row["is_current"]


def test_current_after_an_unchanged_row_for_a_new_build():
    row = view_row(builds=[("b1", at(1)), ("b2", at(4))], publishes=[("b1", DAY1, at(2)), ("b2", DAY1, at(5))],
                   deploys=[("b1", "updated", at(3)), ("b2", "unchanged", at(6))])
    assert row["endpoint_build_id"] == "b2" and row["is_current"]


def test_a_build_without_a_publish_is_one_build_behind_even_with_no_new_date():
    row = view_row(**{**FIRST, "builds": [("b1", at(1)), ("b2", at(4))]})
    assert row["lag_days"] == 0 and row["unpublished_builds"] == 1
    assert row["endpoint_matches_online"] and not row["is_current"]


def test_a_publish_without_a_deploy_row_is_not_current():
    row = view_row(builds=[("b1", at(1)), ("b2", at(4))], publishes=[("b1", DAY1, at(2)), ("b2", DAY1, at(5))],
                   deploys=[("b1", "updated", at(3))])
    assert row["unpublished_builds"] == 0 and row["endpoint_build_id"] == "b1"
    assert not row["endpoint_matches_online"] and not row["is_current"]


@pytest.mark.parametrize("sales_until, lag", [(DAY2, 2)])
def test_new_sales_without_a_publish_show_the_lag(sales_until, lag):
    row = view_row(sales_until=sales_until, **FIRST)
    assert as_date(row["online_sales_date"]) == DAY1 and as_date(row["offline_sales_date"]) == sales_until
    assert row["lag_days"] == lag and not row["is_current"]
