"""The reconciliation series of the exporter (F13, contracts/metrics.md), with a fake statement API."""
from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

import lag_exporter as exporter

SERIES = {
    "retail_reconciliation_bad_rows": 3, "retail_reconciliation_units_delta": 6,
    "retail_reconciliation_net_revenue_delta": 60.5, "retail_reconciliation_missing_in_stream_rows": 1,
    "retail_reconciliation_days": 2,
}
ROW = ["2", "3", "6", "60.50", "1"]  # the SQL API returns text


class Statements:
    def __init__(self, *rows):
        self.rows, self.queries = list(rows), []

    def execute_statement(self, statement, warehouse_id, wait_timeout):
        self.queries.append((statement, warehouse_id))
        row = self.rows.pop(0)
        if isinstance(row, Exception):
            raise row
        return SimpleNamespace(status=SimpleNamespace(state=SimpleNamespace(value="SUCCEEDED"), error=None),
                               result=SimpleNamespace(data_array=[row]))


class Clock:
    seconds = 0.0

    def __call__(self):
        return self.seconds


def build(statements, clock=None):
    config = exporter.load_config({
        "DATABRICKS_HOST": "https://x", "DATABRICKS_CLIENT_ID": "i", "DATABRICKS_CLIENT_SECRET": "s", "WAREHOUSE_ID": "w1"})
    return exporter.ReconciliationCollection(
        lambda: exporter.collect_reconciliation(statements, config.warehouse_id, config.catalog, config.schema),
        config.reconciliation_interval,
        monotonic=clock or Clock())


def series(collection) -> dict:
    registry = exporter.build_registry([collection])
    return {sample.name: sample.value for family in registry.collect() for sample in family.samples}


def test_the_sums_over_all_days_become_the_series_and_only_the_health_view_is_queried():
    statements = Statements(ROW)
    collection = build(statements)
    collection.collect_once()

    assert series(collection) == {**SERIES, "retail_reconciliation_collect_success": 1}
    (query, warehouse), = statements.queries
    assert warehouse == "w1"
    assert "FROM `workspace`.`retail_demo`.v_stream_reconciliation_health" in query
    assert "v_sales" not in query and "bronze" not in query and "silver" not in query


def test_no_rows_gives_absent_series_and_not_zero():
    collection = build(Statements(["0", None, None, None, None]))
    collection.collect_once()

    assert series(collection) == {"retail_reconciliation_collect_success": 1}


def test_a_failure_is_visible_and_the_sample_expires_after_two_intervals():
    clock = Clock()
    collection = build(Statements(ROW, RuntimeError("warehouse refused")), clock)
    collection.collect_once()
    clock.seconds = 900
    collection.collect_once()

    assert series(collection) == {**SERIES, "retail_reconciliation_collect_success": 0}
    clock.seconds = 1800.1
    assert series(collection) == {"retail_reconciliation_collect_success": 0}


def test_it_runs_every_900_seconds_and_never_on_a_scrape():
    statements = Statements(ROW)
    collection = build(statements)
    collection.collect_once()
    for _ in range(5):
        series(collection)

    assert collection.interval == 900 and len(statements.queries) == 1


@pytest.mark.parametrize(("env", "names"), [
    ({}, ["lag"]),
    ({"DATABRICKS_HOST": "https://x", "DATABRICKS_CLIENT_ID": "i", "DATABRICKS_CLIENT_SECRET": "s"}, ["lag"]),
    ({"DATABRICKS_HOST": "https://x", "DATABRICKS_CLIENT_ID": "i", "DATABRICKS_CLIENT_SECRET": "s",
      "WAREHOUSE_ID": "w1"}, ["lag", "reconciliation"]),
])
def test_the_collection_exists_only_with_all_credentials(env, names, caplog):
    caplog.set_level(logging.INFO)
    config = exporter.load_config(env)

    assert [c.name for c in exporter.build_collections(config, env)] == names
