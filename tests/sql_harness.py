"""Run ``src/pipeline/crm_pipeline.sql`` (and the F6 inventory and stock-cover SQL) in DuckDB against fixture files.

The pipeline SQL targets Databricks, so each statement is adapted before it runs:
  - ``CREATE OR REFRESH STREAMING TABLE|MATERIALIZED VIEW`` becomes ``CREATE TABLE`` (constraints and COMMENT dropped)
  - ``[STREAM] read_files('/Volumes/.../raw/odoo/<folder>/')`` reads ``<fixtures>/odoo/<folder>/*.jsonl`` instead
  - ``_metadata.file_path`` becomes the DuckDB ``filename`` column
  - ``try_element_at(a, 1)`` becomes ``a[1]``, ``explode`` becomes ``unnest``, Spark ``DATEDIFF`` gets DuckDB's argument order
Everything else (``QUALIFY``, ``COUNT_IF``, ``GROUP BY ALL``) runs as written. Tables that the CRM file reads from the retail
pipeline (``dim_store``, ``gold_daily_sales``) are created as small stubs.
"""
from __future__ import annotations

import glob
import re
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
PIPELINE_SQL = ROOT / "src" / "pipeline" / "crm_pipeline.sql"
RETAIL_PIPELINE_SQL = ROOT / "src" / "pipeline" / "retail_pipeline.sql"
STOCK_COVER_SQL = ROOT / "src" / "05_stock_cover.sql"
LOW_COVER_ALERT_SQL = ROOT / "src" / "05b_low_cover_alert.sql"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "sql"
VOLUME_PREFIX = "/Volumes/workspace/retail_demo/raw/"

STUBS = """
CREATE TABLE dim_store AS SELECT * FROM (VALUES ('S04', 'Nueva Cordoba', 'Centro')) AS t(store_id, store_name, region);
CREATE TABLE gold_daily_sales AS
  SELECT * FROM (VALUES ('S04', DATE '2026-12-01', 100.0)) AS t(store_id, sale_date, net_revenue);
"""


def split_statements(sql: str) -> list[str]:
    no_comments = "\n".join(re.sub(r"\s--.*$|^--.*$", "", line) for line in sql.splitlines())
    return [s.strip() for s in no_comments.split(";") if s.strip()]


def _read_files(path: str, fixtures: Path, csv: bool = False) -> str:
    assert path.startswith(VOLUME_PREFIX), path
    if csv:  # CSV folders (the retail pipeline) read ``<fixtures>/<folder>/*.csv``
        return f"read_csv_auto('{fixtures / path[len(VOLUME_PREFIX):].rstrip('/') / '*.csv'}', filename = true)"
    pattern = fixtures / path[len(VOLUME_PREFIX):].rstrip("/") / "*.jsonl"  # a glob such as odoo/ids_*/ names several folders
    if not glob.glob(str(pattern)):  # a folder with no files yet: an empty table with the declared columns
        return ("(SELECT CAST(NULL AS BIGINT) AS id, CAST(NULL AS VARCHAR) AS model, CAST(NULL AS VARCHAR) AS snapshot_at, "
                "CAST(NULL AS VARCHAR) AS filename WHERE false)")
    return f"read_json_auto('{pattern}', filename = true, union_by_name = true)"


def _strip_constraints(statement: str) -> str:
    """Remove the ``( CONSTRAINT ... )`` column list that follows the table name."""
    return re.sub(r"^(CREATE TABLE\s+\w+)\s*\(\s*CONSTRAINT.*?\)\s*(?=COMMENT|AS\b)", r"\1 ", statement, flags=re.S)


def adapt(statement: str, fixtures: Path = FIXTURES) -> str:
    s = statement.replace("${catalog}", "workspace").replace("${schema}", "retail_demo")  # bundle variables
    s = re.sub(r"CREATE OR REFRESH (STREAMING TABLE|MATERIALIZED VIEW)", "CREATE TABLE", s)
    s = _strip_constraints(s)
    s = re.sub(r"\bCOMMENT\s+'[^']*'", "", s)
    s = re.sub(
        r"(STREAM\s+)?read_files\(\s*('([^']+)')[^)]*\)",
        lambda m: _read_files(m.group(3), fixtures, "'csv'" in m.group(0)), s, flags=re.S,
    )
    s = re.sub(r"FROM STREAM\((\w+)\)", r"FROM \1", s)
    s = s.replace("current_timestamp()", "current_timestamp")
    s = s.replace("_metadata.file_path", "filename")
    s = re.sub(r"try_element_at\(([\w.]+),\s*1\)", r"\1[1]", s)
    s = s.replace("explode(", "unnest(")
    s = re.sub(
        r"DATEDIFF\(CAST\(([\w.]+) AS DATE\), CAST\(([\w.]+) AS DATE\)\)",
        r"date_diff('day', CAST(\2 AS DATE), CAST(\1 AS DATE))",
        s,
    )
    return s


def build_database(fixtures: Path = FIXTURES, sql_path: Path = PIPELINE_SQL) -> duckdb.DuckDBPyConnection:
    """Create an in-memory database with every table and view of the CRM pipeline, built from the fixture files."""
    con = duckdb.connect(":memory:")
    con.execute("SET TimeZone = 'UTC'")
    con.execute(STUBS)
    for statement in split_statements(Path(sql_path).read_text()):
        con.execute(adapt(statement, Path(fixtures)))
    return con


# --- Retail inventory and stock cover (F6) ---

def split_notebook_statements(path: Path) -> list[str]:
    """Statements of a Databricks SQL notebook file (``-- MAGIC`` and cell separators are comments, so they drop out)."""
    return split_statements(Path(path).read_text())


def _new_workspace() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute("SET TimeZone = 'UTC'")
    con.execute("ATTACH ':memory:' AS workspace")
    con.execute("CREATE SCHEMA workspace.retail_demo")
    con.execute("USE workspace.retail_demo")
    return con


def build_pipeline_inventory_db(fixtures: Path = FIXTURES) -> duckdb.DuckDBPyConnection:
    """Run only the ``bronze_inventory`` and ``silver_inventory`` statements of the retail pipeline on CSV fixtures."""
    con = _new_workspace()
    for statement in split_statements(RETAIL_PIPELINE_SQL.read_text()):
        if re.match(r"CREATE OR REFRESH STREAMING TABLE\s+(bronze|silver)_inventory\b", statement):
            adapted = adapt(statement, Path(fixtures))
            rules = re.findall(r"EXPECT \((.*?)\) ON VIOLATION DROP ROW", statement)
            if rules:  # DuckDB has no expectations: apply every DROP ROW rule as a filter
                where = " AND ".join(f"({r})" for r in rules)
                head, body = re.match(r"^(CREATE TABLE\s+\w+)\s*AS\s*(.*)$", adapted, flags=re.S).groups()
                adapted = f"{head} AS SELECT * FROM ({body}) WHERE {where}"
            con.execute(adapted)
    return con


def build_stock_cover_db(
    inventory_csv: Path | str,
    forecast_csv: Path | str,
    stores_csv: Path | str = ROOT / "data" / "stores" / "stores.csv",
    products_csv: Path | str = ROOT / "data" / "products" / "products.csv",
    inventory_dir: bool = False,
    last_inventory_date: str | None = None,
) -> duckdb.DuckDBPyConnection:
    """Load ``silver_inventory``, ``gold_demand_forecast`` and the two dimensions from CSV files, then run ``05_stock_cover.sql``.

    ``inventory_csv`` is a file, or a glob when ``inventory_dir`` is true (the committed ``data/inventory/*.csv``).
    ``last_inventory_date`` drops later inventory rows to simulate a stale inventory.
    """
    con = _new_workspace()
    source = f"{inventory_csv}" if not inventory_dir else f"{inventory_csv}/*.csv"
    con.execute(
        f"CREATE TABLE silver_inventory AS SELECT inventory_date::DATE AS inventory_date, store_id, product_id, "
        f"closing_stock::INT AS closing_stock, units_delivered::INT AS units_delivered, is_stockout::BOOLEAN AS is_stockout, "
        f"TIMESTAMP '2026-12-01 00:00:00' AS ingested_at FROM read_csv_auto('{source}')"
    )
    if last_inventory_date:
        con.execute("DELETE FROM silver_inventory WHERE inventory_date > ?::DATE", [last_inventory_date])
    con.execute(
        f"CREATE TABLE gold_demand_forecast AS SELECT store_id, product_id, sale_date::DATE AS sale_date, "
        f"forecast_units::DOUBLE AS forecast_units, forecast_p10::DOUBLE AS forecast_p10, forecast_p90::DOUBLE AS forecast_p90 "
        f"FROM read_csv_auto('{forecast_csv}')"
    )
    con.execute(f"CREATE TABLE dim_store AS SELECT store_id, store_name FROM read_csv_auto('{stores_csv}')")
    con.execute(f"CREATE TABLE dim_product AS SELECT product_id, product_name, category FROM read_csv_auto('{products_csv}')")
    for statement in split_notebook_statements(STOCK_COVER_SQL):
        con.execute(adapt(statement))
    return con
