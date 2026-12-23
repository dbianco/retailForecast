"""F17: the three queries of ``src/10_lineage_walkthrough.sql`` run in DuckDB on made-up lineage records.

This checks the logic of the queries, not what Databricks records nor whether its engine accepts them.
"""
from __future__ import annotations

import re
from datetime import datetime

import duckdb
import pytest
from sql_harness import ROOT, split_notebook_statements

NOTEBOOK = ROOT / "src" / "10_lineage_walkthrough.sql"
SYSTEM_TABLE = "system.access.table_lineage"
COLUMNS = (
    ("source_table_full_name", "VARCHAR"),
    ("target_table_full_name", "VARCHAR"),
    ("source_path", "VARCHAR"),
    ("source_type", "VARCHAR"),
    ("target_type", "VARCHAR"),
    ("entity_type", "VARCHAR"),
    ("entity_id", "VARCHAR"),
    ("event_time", "TIMESTAMP"),
)
SCHEMA = "workspace.retail_demo."
STREAM, DAILY, PRODUCT = SCHEMA + "bronze_sales_stream", SCHEMA + "gold_daily_sales", SCHEMA + "dim_product"


def step(source=None, target=None, *, path=None, source_type="TABLE", target_type="TABLE", entity="PIPELINE",
         entity_id="p1", at=1):
    """One lineage record. Short names get the demo schema; a target of None with target_type None is a read."""
    def full(name):
        return name if name is None or "." in name else SCHEMA + name

    return (full(source), full(target), path, source_type, target_type, entity, entity_id, datetime(2026, 12, at))


def read(source, *, entity="DASHBOARD_V3", entity_id="d1", at=1):
    return step(source, None, target_type=None, entity=entity, entity_id=entity_id, at=at)


def statements() -> dict[str, str]:
    """The notebook statements by question: (a), (b), (c), in that order."""
    found = split_notebook_statements(NOTEBOOK)
    assert len(found) == 3
    return dict(zip("abc", found))


def run(question: str, records) -> list[dict]:
    con = duckdb.connect(":memory:")
    con.execute(f"CREATE TABLE lineage ({', '.join(f'{name} {kind}' for name, kind in COLUMNS)})")
    if records:
        con.executemany("INSERT INTO lineage VALUES (?, ?, ?, ?, ?, ?, ?, ?)", records)
    sql = statements()[question].replace(SYSTEM_TABLE, "lineage").replace("array(", "list_value(")
    result = con.execute(sql)
    names = [d[0] for d in result.description]
    return [dict(zip(names, row)) for row in result.fetchall()]


def objects(rows) -> list[tuple[int, str]]:
    return [(r["distance"], r["object_name"].removeprefix(SCHEMA)) for r in rows if r["object_name"]]


@pytest.mark.parametrize("question", "abc")
def test_empty_record_gives_no_rows(question):
    assert run(question, []) == []


def test_trace_follows_three_steps_downstream():
    records = [step("bronze_sales_stream", "v1", target_type="VIEW"), step("v1", "v2"), step("v2", "v3")]
    rows = run("a", records)
    assert objects(rows) == [(1, "v1"), (2, "v2"), (3, "v3")]
    assert rows[0]["object_kind"] == "VIEW"


def test_shortcut_through_a_view_gives_the_smaller_distance():
    records = [step("bronze_sales_stream", "v1"), step("v1", "v2"), step("bronze_sales_stream", "v2")]
    assert objects(run("a", records)) == [(1, "v1"), (1, "v2")]


def test_cycle_ends_and_repeats_nothing():
    down = [step("bronze_sales_stream", "v1"), step("v1", "v2"), step("v2", "bronze_sales_stream"), step("v2", "v1")]
    assert objects(run("a", down)) == [(1, "v1"), (2, "v2")]


def upstream_steps(records) -> list[tuple[int, str, str]]:
    return [(r["distance"], r["source_name"].removeprefix(SCHEMA), r["target_name"].removeprefix(SCHEMA))
            for r in run("b", records)]


def test_upstream_never_lists_the_start_as_its_own_source():
    records = [step("t1", "gold_daily_sales"), step("t2", "t1"), step("gold_daily_sales", "t2")]
    assert upstream_steps(records) == [(1, "t1", "gold_daily_sales"), (2, "t2", "t1")]


def test_upstream_keeps_every_step_of_a_cycle_that_avoids_the_start():
    records = [step("t1", "gold_daily_sales"), step("t2", "t1"), step("t1", "t2")]
    assert upstream_steps(records) == [(1, "t1", "gold_daily_sales"), (2, "t2", "t1"), (3, "t1", "t2")]


def test_impact_reaches_a_derived_object_two_steps_away_with_its_kind():
    records = [
        step("dim_product", "gold_daily_sales", target_type="MATERIALIZED_VIEW"),
        step("gold_daily_sales", "sales_metrics", target_type="METRIC_VIEW"),
    ]
    rows = run("c", records)
    assert [(r["what"], r["distance"], r["object_name"].removeprefix(SCHEMA), r["object_kind"]) for r in rows] == [
        ("derived object", 1, "gold_daily_sales", "MATERIALIZED_VIEW"),
        ("derived object", 2, "sales_metrics", "METRIC_VIEW"),
    ]


def test_impact_gives_one_row_for_an_object_reached_by_two_paths():
    records = [
        step("dim_product", "t1"),
        step("dim_product", "t2"),
        step("t1", "t3", at=2),
        step("t2", "t3", at=5),
        step("dim_product", "t4"),
        step("t1", "t4"),
    ]
    rows = run("c", records)
    assert objects(rows) == [(1, "t1"), (1, "t2"), (1, "t4"), (2, "t3")]
    assert rows[-1]["last_seen"] == datetime(2026, 12, 5)


def test_impact_cycle_ends_and_repeats_nothing():
    records = [step("dim_product", "t1"), step("t1", "t2"), step("t2", "t1"), step("t2", "dim_product")]
    assert objects(run("c", records)) == [(1, "t1"), (2, "t2")]


@pytest.mark.parametrize("question, edge", [
    ("a", ("bronze_sales_stream", "v1")),
    ("b", ("silver_sales", "gold_daily_sales")),
    ("c", ("dim_product", "gold_daily_sales")),
])
def test_self_step_is_dropped_and_does_not_move_last_seen(question, edge):
    source, target = edge
    records = [step(source, target, at=1), step(target, target, at=9), step(source, source, at=9)]
    rows = run(question, records)
    assert len(rows) == 1
    assert rows[0]["last_seen"] == datetime(2026, 12, 1)


@pytest.mark.parametrize("question, edge", [
    ("a", ("bronze_sales_stream", "v1")),
    ("b", ("silver_sales", "gold_daily_sales")),
    ("c", ("dim_product", "gold_daily_sales")),
])
def test_many_runs_give_one_row_with_the_latest_time(question, edge):
    rows = run(question, [step(*edge, at=day) for day in (3, 7, 5)])
    assert len(rows) == 1
    assert rows[0]["last_seen"] == datetime(2026, 12, 7)


def test_upstream_shows_the_latest_named_writer_and_unrecorded():
    records = [
        step("silver_sales", "gold_daily_sales", source_type="STREAMING_TABLE", entity="NOTEBOOK", entity_id="n1", at=2),
        step("silver_sales", "gold_daily_sales", source_type="STREAMING_TABLE", entity="PIPELINE", entity_id="p9", at=4),
        step("silver_sales", "gold_daily_sales", source_type="STREAMING_TABLE", entity=None, entity_id=None, at=6),
        step("dim_store", "gold_daily_sales", entity=None, entity_id=None),
    ]
    rows = {r["source_name"].removeprefix(SCHEMA): r for r in run("b", records)}
    silver, store = rows["silver_sales"], rows["dim_store"]
    assert (silver["written_by"], silver["writer_id"], silver["last_seen"]) == ("PIPELINE", "p9", datetime(2026, 12, 6))
    assert silver["source_kind"] == "STREAMING_TABLE"
    assert (store["written_by"], store["writer_id"]) == ("unrecorded", None)


def test_upstream_shows_the_path_of_a_file_step():
    path = "/Volumes/workspace/retail_demo/raw/products"
    records = [step("dim_product", "gold_daily_sales"), step(None, "dim_product", path=path, source_type="PATH")]
    rows = run("b", records)
    assert [(r["distance"], r["source_name"], r["source_kind"]) for r in rows] == [
        (1, PRODUCT, "TABLE"), (2, path, "PATH")]


def test_impact_lists_a_reader_once_per_object_read():
    records = [
        step("dim_product", "gold_daily_sales"),
        read("dim_product", at=2),
        read("gold_daily_sales", at=3),
        read("gold_daily_sales", at=8),
        read("unrelated", entity_id="d2"),
    ]
    rows = run("c", records)
    assert objects(rows) == [(1, "gold_daily_sales")]
    readers = [r for r in rows if r["what"] == "reader"]
    assert [(r["distance"], r["reads"], r["object_kind"], r["reader_id"]) for r in readers] == [
        (1, PRODUCT, "DASHBOARD_V3", "d1"), (2, DAILY, "DASHBOARD_V3", "d1")]
    assert readers[1]["last_seen"] == datetime(2026, 12, 8)
    assert all(r["object_name"] is None for r in readers)


def test_write_to_a_path_is_not_a_reader():
    assert run("c", [step("dim_product", None, target_type="PATH")]) == []


@pytest.mark.parametrize("question, edge", [
    ("a", ("workspace.other.bronze_sales_stream", "workspace.other.v1")),
    ("b", ("workspace.other.silver_sales", "workspace.other.gold_daily_sales")),
    ("c", ("other.retail_demo.dim_product", "other.retail_demo.gold_daily_sales")),
])
def test_same_name_in_another_schema_is_not_mixed_in(question, edge):
    assert run(question, [step(*edge)]) == []


# --- Static checks (FR-003, FR-008) ---

def test_each_statement_only_reads_the_lineage_table():
    for sql in statements().values():
        assert sql.startswith("WITH")
        ctes = set(re.findall(r"(\w+)(?:\s*\([^()]*\))?\s+AS\s*\(", sql))
        sources = set(re.findall(r"\b(?:FROM|JOIN)\s+([\w.]+)", sql))
        assert sources - ctes == {SYSTEM_TABLE}
        assert not re.search(r"\b(INSERT|UPDATE|DELETE|MERGE|CREATE|DROP|ALTER|TRUNCATE|COPY|GRANT|REVOKE|USE)\b", sql, re.I)


def test_no_statement_names_another_column_of_the_system_table():
    assert len(COLUMNS) == 8
    for sql in statements().values():
        for column in ("target_path", "entity_run_id", "entity_metadata", "event_date", "direct_access"):
            assert not re.search(rf"\b{column}\b", sql), column


def test_notebook_uses_no_widget_or_parameter():
    text = NOTEBOOK.read_text()
    assert not re.search(r"dbutils|CREATE WIDGET|getArgument|\$\{", text)
    for sql in statements().values():
        assert not re.search(r"(?<![:\w]):[a-z]\w*", sql), "named parameter"
