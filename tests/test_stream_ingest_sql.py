"""F12 reconciliation and status views (``01c_stream_reconciliation.sql``) in DuckDB, and the local comparison's text."""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal

import pytest
from sql_harness import (
    ACCESS_SQL,
    RETAIL_PIPELINE_SQL,
    STREAM_RECONCILIATION_SQL,
    build_stream_reconciliation_db,
    set_groups,
    split_statements,
)

from stream_ingest_lib import BRONZE_COLUMNS
from stream_reconcile_lib import comparison_sql
from stream_reconcile_local import SILVER_SALES_FILTER

DAY = dt.date(2026, 11, 26)
STORES = [("S01", "AMBA"), ("S02", "Centro")]
_offset = iter(range(10**6))


def event(basket="b1", product="P001", store="S01", qty=2, price="10.00", discount="0.0000", day=DAY, hour=12,
          partition=0, offset=None, **extra) -> dict:
    return {
        "store_id": store, "product_id": product, "basket_id": basket, "qty": qty,
        "unit_price": Decimal(price), "discount_pct": Decimal(discount),
        "event_ts": dt.datetime(day.year, day.month, day.day, hour, tzinfo=dt.timezone.utc),
        "broker_timestamp": dt.datetime(2026, 12, 22, 10, tzinfo=dt.timezone.utc), "timestamp_type": 1,
        "ingested_at": dt.datetime(2026, 12, 22, 10, 0, 5, tzinfo=dt.timezone.utc),
        "kafka_topic": "retail.sales.line.v1", "kafka_partition": partition,
        "kafka_offset": next(_offset) if offset is None else offset, **extra,
    }


def sale(units, revenue, store="S01", product="P001", day=DAY) -> tuple:
    return (day, store, product, units, revenue)


def both(events, sales, groups=("retail-hq",)) -> list[dict]:
    """The rows of the whole view, checked against the extracted comparison text that local Spark runs."""
    wrapped = build_stream_reconciliation_db(events, sales, STORES, BRONZE_COLUMNS)
    set_groups(wrapped, groups)
    view = wrapped.execute("SELECT * FROM v_sales_batch_vs_stream ORDER BY business_date, store_id, product_id").df()
    plain = build_stream_reconciliation_db(events, sales, STORES, BRONZE_COLUMNS, comparison_only=True)
    text = plain.execute(f"SELECT * FROM ({comparison_sql()}) c ORDER BY business_date, store_id, product_id").df()
    if "retail-hq" in groups:
        assert view.drop(columns="region").to_dict("records") == text.to_dict("records")
    rows = view.to_dict("records")
    for row in rows:
        row["business_date"] = row["business_date"].date()
    return rows


def only(rows: list[dict]) -> dict:
    assert len(rows) == 1
    return rows[0]


def test_a_fully_replayed_day_has_zero_bad_rows():
    events = [event("b1", qty=2, discount="0.1000"), event("b2", qty=3, discount="0.1000"),
              event("b3", product="P002", store="S02", qty=1, price="9.99")]
    rows = both(events, [sale(5, 45.0), sale(1, 9.99, store="S02", product="P002")])

    assert [r["is_bad"] for r in rows] == [False, False]
    assert (rows[0]["batch_units"], rows[0]["stream_units"], rows[0]["units_diff"], rows[0]["batch_rows"]) == (5, 5, 0, 1)
    assert (rows[0]["batch_net_revenue"], rows[0]["stream_net_revenue"], rows[0]["net_revenue_diff"]) == (45, 45, 0)
    assert rows[0]["region"] == "AMBA"


def test_revenue_is_rounded_after_summing():
    events = [event(f"b{i}", qty=1, price="0.05", discount="0.1000") for i in range(3)]  # 3 x 0.045 = 0.135

    assert float(only(both(events, [sale(3, 0.135)]))["stream_net_revenue"]) == pytest.approx(0.14)


def test_a_replayed_duplicate_counts_once_taking_the_lowest_partition_and_offset():
    events = [event(qty=9, partition=1, offset=0), event(qty=2, partition=0, offset=7), event(qty=8, partition=0, offset=8)]

    row = only(both(events, [sale(2, 20.0)]))

    assert (row["stream_units"], row["is_bad"]) == (2, False)


def test_records_with_a_decode_error_are_excluded():
    events = [event(), event("b2", decode_error="corrupt payload")]

    assert only(both(events, [sale(2, 20.0)]))["stream_units"] == 2


def test_missing_units_are_flagged_with_both_figures():
    row = only(both([event(qty=2)], [sale(3, 30.0)]))

    assert (row["batch_units"], row["stream_units"], row["units_diff"], row["is_bad"]) == (3, 2, -1, True)
    assert float(row["net_revenue_diff"]) == -10.0


@pytest.mark.parametrize(("batch_revenue", "bad"), [(20.01, False), (19.99, False), (20.02, True), (19.98, True)])
def test_the_revenue_tolerance_is_one_cent_per_batch_row(batch_revenue, bad):
    assert bool(only(both([event(qty=2)], [sale(2, batch_revenue)]))["is_bad"]) is bad


def test_the_tolerance_grows_with_the_number_of_batch_rows():
    row = only(both([event(qty=2)], [sale(1, 10.01), sale(1, 10.01)]))

    assert (row["batch_rows"], row["is_bad"]) == (2, False)


def test_rows_on_one_side_only_are_reported():
    events = [event(product="P009", basket="x")]
    rows = both(events, [sale(4, 40.0, product="P001")])

    assert [(r["product_id"], r["batch_units"], r["stream_units"], r["batch_rows"], r["is_bad"]) for r in rows] == [
        ("P001", 4, 0, 1, True), ("P009", 0, 2, 0, True)]


def test_a_batch_day_without_events_is_absent():
    rows = both([event()], [sale(2, 20.0), sale(5, 50.0, day=dt.date(2026, 11, 27))])

    assert [r["business_date"] for r in rows] == [DAY]


def test_the_business_day_is_the_utc_date_whatever_the_session_time_zone():
    events = [event(hour=23)]
    con = build_stream_reconciliation_db(events, [sale(2, 20.0)], STORES, BRONZE_COLUMNS)
    con.execute("SET TimeZone = 'Asia/Tokyo'")

    assert con.execute("SELECT business_date, is_bad FROM v_sales_batch_vs_stream").fetchall() == [(DAY, False)]


def test_an_empty_stream_gives_no_rows():
    assert both([], [sale(2, 20.0)]) == []


def test_a_region_user_sees_only_their_stores_and_an_unknown_store_is_hq_only():
    events = [event("b1"), event("b2", store="S02"), event("b3", store="S99")]
    sales = [sale(2, 20.0), sale(2, 20.0, store="S02"), sale(2, 20.0, store="S99")]

    assert [r["store_id"] for r in both(events, sales)] == ["S01", "S02", "S99"]
    assert [r["store_id"] for r in both(events, sales, ("retail-region-centro",))] == ["S02"]
    assert both(events, sales, ()) == []


def test_the_status_view_reports_progress_per_partition():
    newer = dt.datetime(2026, 12, 22, 11, tzinfo=dt.timezone.utc)
    events = [event(partition=0, offset=4), event(partition=0, offset=5, broker_timestamp=newer, timestamp_type=0),
              event(partition=1, offset=0, decode_error="empty value")]
    con = build_stream_reconciliation_db(events, [], STORES, BRONZE_COLUMNS)

    rows = con.execute(
        "SELECT kafka_topic, kafka_partition, next_offset, epoch_ms(newest_broker_timestamp), decode_errors, timestamp_type "
        "FROM v_sales_stream_status ORDER BY kafka_partition").fetchall()

    assert rows == [
        ("retail.sales.line.v1", 0, 6, int(newer.timestamp() * 1000), 0, 0),
        ("retail.sales.line.v1", 1, 1, int(dt.datetime(2026, 12, 22, 10, tzinfo=dt.timezone.utc).timestamp() * 1000), 1, 1),
    ]


def _statements() -> list[str]:
    return split_statements(STREAM_RECONCILIATION_SQL.read_text())


def _grants(object_name: str) -> list[str]:
    return [s for s in _statements() if re.match(rf"GRANT\b.*\bON\s+(TABLE|VIEW)\s+{object_name}\b", s, flags=re.S)]


def test_the_bronze_table_is_granted_to_hq_only_before_any_view_is_created():
    statements = _statements()
    grant = only([s for s in statements if s.startswith("GRANT") and "bronze_sales_stream" in s])
    first_view = next(i for i, s in enumerate(statements) if re.match(r"CREATE\b.*\bVIEW\b", s))

    assert statements.index(grant) < first_view
    assert grant.endswith("TO `retail-hq`")


def _seven_groups() -> set[str]:
    """``retail-hq`` and the six region groups named by ``05_access_control.sql``."""
    regions = re.search(r"\(([a-z]+(?:, [a-z]+)+)\) sees its region", ACCESS_SQL.read_text()).group(1).split(", ")
    assert len(regions) == 6
    return {"retail-hq", *(f"retail-region-{region}" for region in regions)}


CHAIN_WIDE_VIEWS = ("v_sales_stream_status", "v_stream_reconciliation_health")


def test_the_filtered_view_keeps_its_grant():
    assert only(_grants("v_sales_batch_vs_stream")).endswith("TO `account users`")


@pytest.mark.parametrize("view", CHAIN_WIDE_VIEWS)
def test_the_chain_wide_views_are_granted_to_the_seven_retail_groups_one_grant_each(view):
    principals = [re.fullmatch(r"GRANT SELECT ON VIEW \w+ TO `([^`]+)`", s).group(1) for s in _grants(view)]

    assert sorted(principals) == sorted(_seven_groups())


def test_no_other_object_is_granted_to_a_region_group():
    chain_wide = [s for view in CHAIN_WIDE_VIEWS for s in _grants(view)]

    assert not [s for s in _statements() if s.startswith("GRANT") and "retail-region" in s and s not in chain_wide]


def test_the_comparison_view_has_the_columns_of_before():
    con = build_stream_reconciliation_db([event()], [sale(2, 20.0)], STORES, BRONZE_COLUMNS)

    columns = [row[0] for row in con.execute("DESCRIBE v_sales_batch_vs_stream").fetchall()]

    assert columns == [
        "business_date", "store_id", "product_id", "region", "batch_units", "stream_units", "units_diff",
        "batch_net_revenue", "stream_net_revenue", "net_revenue_diff", "batch_rows", "is_bad"]


HEALTH_COLUMNS = ["sale_date", "bad_row_count", "total_batch_units", "total_stream_units", "total_units_delta",
                  "total_net_revenue_delta", "missing_in_stream_count"]


def health(events, sales, groups=("retail-hq",)) -> list[tuple]:
    con = build_stream_reconciliation_db(events, sales, STORES, BRONZE_COLUMNS)
    set_groups(con, groups)
    result = con.execute("SELECT * FROM v_stream_reconciliation_health ORDER BY sale_date")
    assert [column[0] for column in result.description] == HEALTH_COLUMNS
    return [(row[0], *(int(row[1]), int(row[2]), int(row[3]), int(row[4]), float(row[5]), int(row[6])))
            for row in result.fetchall()]


@pytest.mark.parametrize("groups", [("retail-hq",), ("retail-region-centro",), ()])
def test_the_health_view_is_the_same_for_any_group_and_opposite_differences_do_not_cancel(groups):
    next_day = dt.date(2026, 11, 27)
    events = [event("b1", qty=3), event("b2", store="S02", qty=1), event("b3", day=next_day)]
    sales = [sale(2, 20.0), sale(2, 20.0, store="S02"), sale(4, 40.0, product="P009"), sale(2, 20.0, day=next_day)]

    assert health(events, sales, groups) == [(DAY, 3, 8, 4, 1 + 1 + 4, 60.0, 1), (next_day, 0, 2, 2, 0, 0.0, 0)]


def test_the_health_view_of_an_empty_stream_has_no_rows():
    assert health([], [sale(2, 20.0)]) == []


@pytest.mark.parametrize("text", [
    "-- comparison:begin\nSELECT 1\n",
    "SELECT 1\n-- comparison:end\n",
    "-- comparison:begin\n-- comparison:begin\nSELECT 1\n-- comparison:end\n",
    "-- comparison:end\nSELECT 1\n-- comparison:begin\n",
])
def test_a_missing_or_repeated_marker_fails(tmp_path, text):
    path = tmp_path / "x.sql"
    path.write_text(text)

    with pytest.raises(ValueError, match="comparison"):
        comparison_sql(path)


def test_the_comparison_text_has_no_region_and_reads_only_the_two_tables():
    text = comparison_sql()

    assert "region" not in text and "dim_store" not in text and "QUALIFY" not in text.upper()
    assert "silver_sales" in text and "bronze_sales_stream" in text


def test_the_local_batch_filter_covers_every_drop_rule_of_silver_sales():
    statement = next(s for s in split_statements(RETAIL_PIPELINE_SQL.read_text())
                     if re.match(r"CREATE OR REFRESH STREAMING TABLE\s+silver_sales\b", s))
    rules = re.findall(r"EXPECT \((.*?)\) ON VIOLATION DROP ROW", statement)

    assert rules
    for rule in rules:
        assert rule in SILVER_SALES_FILTER, rule
