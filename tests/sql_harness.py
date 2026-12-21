"""Run ``src/pipeline/crm_pipeline.sql`` in DuckDB against fixture files.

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


def _read_files(path: str, fixtures: Path) -> str:
    assert path.startswith(VOLUME_PREFIX), path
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
    s = re.sub(r"(STREAM\s+)?read_files\(\s*('([^']+)')[^)]*\)", lambda m: _read_files(m.group(3), fixtures), s, flags=re.S)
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
