"""Run ``src/pipeline/crm_pipeline.sql`` (and the F6 inventory and stock-cover SQL) in DuckDB against fixture files.

The pipeline SQL targets Databricks, so each statement is adapted before it runs:
  - ``CREATE OR REFRESH STREAMING TABLE|MATERIALIZED VIEW`` becomes ``CREATE TABLE`` (constraints and COMMENT dropped)
  - ``[STREAM] read_files('/Volumes/.../raw/odoo/<folder>/')`` reads ``<fixtures>/odoo/<folder>/*.jsonl`` instead
  - ``_metadata.file_path`` becomes the DuckDB ``filename`` column
  - ``try_element_at(a, 1)`` becomes ``a[1]``, ``explode`` becomes ``unnest``, Spark ``DATEDIFF`` gets DuckDB's argument order
  - ``WITH ROW FILTER``, column ``MASK`` and the typed column list of a materialized view are removed
  - ``collect_set``, ``array_sort``, ``array_except``, ``array()`` and ``exists(arr, x -> ...)`` become their DuckDB equivalents
Everything else (``QUALIFY``, ``COUNT_IF``, ``GROUP BY ALL``) runs as written. Tables that the CRM file reads from the retail
pipeline (``dim_store``, ``gold_daily_sales``) are created as small stubs.

Access control (F7): the functions of ``src/05_access_control.sql`` become DuckDB macros, ``set_groups`` decides what
``is_account_group_member`` answers, and ``filtered_rows`` applies the row filter and column mask that the SQL files declare
for a table. DuckDB has neither, so this checks the logic of the functions and declarations, not the platform's enforcement.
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
ACCESS_SQL = ROOT / "src" / "05_access_control.sql"
APPLY_ACCESS_SQL = ROOT / "src" / "05c_apply_access.sql"
CRM_AI_SETUP_SQL = ROOT / "src" / "09_crm_ai_setup.sql"
DEFAULT_GROUPS = ("retail-hq",)
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "sql"
VOLUME_PREFIX = "/Volumes/workspace/retail_demo/raw/"

STUBS = """
CREATE TABLE dim_store AS SELECT * FROM (VALUES ('S04', 'Nueva Cordoba', 'Centro'), ('S01', 'Palermo', 'AMBA'))
  AS t(store_id, store_name, region);
CREATE TABLE gold_daily_sales AS
  SELECT * FROM (VALUES ('S04', DATE '2026-12-01', 100.0, 'Centro'), ('S01', DATE '2026-12-01', 250.0, 'AMBA'))
  AS t(store_id, sale_date, net_revenue, region);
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
    rows = f"read_json_auto('{pattern}', filename = true, union_by_name = true)"
    if path.rstrip("/").endswith("/crm_lead"):  # the pipeline declares ``description``, which most fixtures do not carry
        return f"(SELECT * FROM {rows} UNION ALL BY NAME SELECT CAST(NULL AS VARCHAR) AS description WHERE false)"
    return rows


def _strip_constraints(statement: str) -> str:
    """Remove the ``( CONSTRAINT ... )`` column list that follows the table name."""
    return re.sub(r"^(CREATE TABLE\s+\w+)\s*\(\s*CONSTRAINT.*?\)\s*(?=COMMENT|AS\b)", r"\1 ", statement, flags=re.S)


def _translate_exists(sql: str) -> str:
    """Spark ``exists(array, x -> predicate)`` as ``(len(list_filter(array, x -> predicate)) > 0)``."""
    pattern = re.compile(r"\bexists\(\s*(\w+)\s*,\s*(\w+)\s*->", flags=re.I)
    while match := pattern.search(sql):
        depth, end = 1, match.end()
        while depth:  # find the parenthesis that closes exists(
            depth += {"(": 1, ")": -1}.get(sql[end], 0)
            end += 1
        predicate = sql[match.end():end - 1]
        array, variable = match.groups()
        sql = f"{sql[:match.start()]}(len(list_filter({array}, {variable} ->{predicate})) > 0){sql[end:]}"
    return sql


def _translate_spark_functions(sql: str) -> str:
    sql = re.sub(r"\bcollect_set\(([\w.]+)\)", r"list(DISTINCT \1) FILTER (WHERE \1 IS NOT NULL)", sql)
    sql = sql.replace("array_sort(", "list_sort(")
    sql = re.sub(r"\barray\(\)", "[]", sql)
    # Plain column references only; a NULL second array counts as empty (DuckDB ``list()`` over no rows is NULL)
    sql = re.sub(
        r"\barray_except\(([\w.]+),\s*([\w.]+)\)",
        r"list_filter(\1, x -> NOT list_contains(COALESCE(\2, []), x))", sql,
    )
    return _translate_exists(sql)


def _call_arguments(sql: str, start: int) -> tuple[list[str], int]:
    """The top-level arguments of the call whose opening parenthesis ends at ``start``, and the index after it closes."""
    arguments, depth, quoted, mark = [], 1, False, start
    for i in range(start, len(sql)):
        char = sql[i]
        if char == "'":
            quoted = not quoted
        elif not quoted:
            depth += {"(": 1, ")": -1}.get(char, 0)
            if depth == 0 or (depth == 1 and char == ","):
                arguments.append(sql[mark:i].strip())
                mark = i + 1
            if depth == 0:
                return arguments, i + 1
    raise ValueError("unbalanced parentheses")


def _rewrite_calls(sql: str, name: str, rewrite) -> str:
    """Replace each ``name(...)`` call with ``rewrite(arguments, rest)``, which returns the new text and the rest."""
    done = ""
    while match := re.search(rf"\b{name}\(", sql, flags=re.I):
        arguments, end = _call_arguments(sql, match.end())
        text, rest = rewrite(arguments, sql[end:])
        done, sql = done + sql[:match.start()], rest
        done += _rewrite_calls(text, name, rewrite)
    return done + sql


def _listagg(arguments: list[str], rest: str) -> tuple[str, str]:
    match = re.match(r"\s*WITHIN GROUP\s*\(", rest, flags=re.I)
    order, end = _call_arguments(rest, match.end())
    return f"string_agg({', '.join(arguments)} {', '.join(order)})", rest[end:]


def _translate_crm_ai(sql: str) -> str:
    """The functions of the F16 SQL: ``sha2``, ``listagg``, ``from_utc_timestamp`` and Spark's replace-all regexp."""
    sql = _rewrite_calls(sql, "sha2", lambda a, rest: (f"sha256({a[0]})", rest))
    sql = _rewrite_calls(sql, "listagg", _listagg)
    sql = _rewrite_calls(sql, "from_utc_timestamp", lambda a, rest: (f"(CAST({a[0]} AS TIMESTAMPTZ) AT TIME ZONE {a[1]})", rest))
    # The rewritten name is restored afterwards, so that the search does not find it again
    sql = _rewrite_calls(sql, "regexp_replace", lambda a, rest: (f"regexp_replace_all__({', '.join(a)}, 'g')", rest))
    return sql.replace("regexp_replace_all__(", "regexp_replace(")


def adapt(statement: str, fixtures: Path = FIXTURES) -> str:
    s = statement.replace("${catalog}", "workspace").replace("${schema}", "retail_demo")  # bundle variables
    s = re.sub(r"CREATE OR REFRESH (STREAMING TABLE|MATERIALIZED VIEW)", "CREATE TABLE", s)
    s = re.sub(r"\bWITH ROW FILTER\s+[\w.]+\s+ON\s*\(\s*\w+\s*\)", "", s)
    s = re.sub(r"\s+MASK\s+[\w.]+", "", s)
    s = _strip_constraints(s)
    # A typed column list (needed to declare a mask): names and types only, so it holds no parentheses
    s = re.sub(r"^(CREATE TABLE\s+\w+)\s*\([^()]*\)\s*(?=COMMENT|AS\b)", r"\1 ", s)
    s = _translate_spark_functions(s)
    s = re.sub(r"\bCOMMENT\s+'[^']*'", "", s)
    s = re.sub(
        r"(STREAM\s+)?read_files\(\s*('([^']+)')[^)]*\)",
        lambda m: _read_files(m.group(3), fixtures, "'csv'" in m.group(0)), s, flags=re.S,
    )
    s = re.sub(r"FROM STREAM\((\w+)\)", r"FROM \1", s)
    s = s.replace("current_timestamp()", "current_timestamp")
    s = _translate_crm_ai(s)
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
    load_access_functions(con)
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
    con.execute(f"CREATE TABLE dim_store AS SELECT store_id, store_name, region FROM read_csv_auto('{stores_csv}')")
    con.execute(f"CREATE TABLE dim_product AS SELECT product_id, product_name, category FROM read_csv_auto('{products_csv}')")
    load_access_functions(con)
    for statement in split_notebook_statements(STOCK_COVER_SQL):
        con.execute(adapt(statement))
    return con


# --- AI on CRM notes (F16) ---

def load_crm_ai(con: duckdb.DuckDBPyConnection) -> None:
    """Run ``09_crm_ai_setup.sql`` on a pipeline database. DuckDB has no row filters, so those statements are skipped."""
    for statement in split_notebook_statements(CRM_AI_SETUP_SQL):
        if not statement.startswith("ALTER TABLE"):
            con.execute(adapt(statement).replace("workspace.retail_demo.", ""))


# --- Access control (F7) ---

def set_groups(con: duckdb.DuckDBPyConnection, groups) -> None:
    """Make ``is_account_group_member`` answer for a user in ``groups`` (a literal list: DuckDB lambdas reject subqueries)."""
    literal = ", ".join(f"'{g}'" for g in groups)
    con.execute(f"CREATE OR REPLACE MACRO is_account_group_member(g) AS list_contains([{literal}]::VARCHAR[], g)")


def load_access_functions(con: duckdb.DuckDBPyConnection, groups=DEFAULT_GROUPS, path: Path = ACCESS_SQL) -> None:
    """Create each SQL function of ``05_access_control.sql`` (or ``path``) as a macro (its ``assert_true`` guard is skipped)."""
    set_groups(con, groups)
    con.execute("CREATE OR REPLACE MACRO assert_true(c, message) AS CASE WHEN c THEN NULL ELSE error(message) END")
    for statement in split_notebook_statements(path):
        match = re.match(
            r"CREATE OR REPLACE FUNCTION\s+([\w.]+)\s*\(([^)]*)\)\s*RETURNS\s.*?\bRETURN\b(.*)$", statement, flags=re.S)
        if not match:
            continue
        name, parameters, body = match.groups()
        names = ", ".join(p.split()[0] for p in parameters.split(","))
        con.execute(f"CREATE OR REPLACE MACRO {name.split('.')[-1]}({names}) AS {_translate_spark_functions(body)}")


def access_rules() -> tuple[dict, dict]:
    """Row filters ``{table: (function, column)}`` and masks ``{table: {column: function}}`` declared in the SQL files."""
    filters, masks = {}, {}
    for path in (RETAIL_PIPELINE_SQL, PIPELINE_SQL):
        for statement in split_statements(path.read_text()):
            view = re.match(r"CREATE OR REFRESH MATERIALIZED VIEW\s+(\w+)", statement)
            if not view:
                continue
            row_filter = re.search(r"\bWITH ROW FILTER\s+([\w.${}]+)\s+ON\s*\(\s*(\w+)\s*\)", statement)
            if row_filter:
                filters[view.group(1)] = (row_filter.group(1).split(".")[-1], row_filter.group(2))
            for column, function in re.findall(r"(\w+)\s+[\w<>]+\s+MASK\s+([\w.${}]+)", statement):
                masks.setdefault(view.group(1), {})[column] = function.split(".")[-1]
    for statement in split_notebook_statements(APPLY_ACCESS_SQL) + split_notebook_statements(CRM_AI_SETUP_SQL):
        match = re.match(r"ALTER TABLE\s+([\w.]+)\s+SET ROW FILTER\s+([\w.]+)\s+ON\s*\(\s*(\w+)\s*\)", statement)
        if match:
            table, function, column = match.groups()
            filters[table.split(".")[-1]] = (function.split(".")[-1], column)
    return filters, masks


def filtered_rows(con: duckdb.DuckDBPyConnection, table: str):
    """``table`` as the current groups see it, as a DataFrame: declared row filter and column masks applied."""
    filters, masks = access_rules()
    replace = ", ".join(f"{function}({column}) AS {column}" for column, function in masks.get(table, {}).items())
    select = f"SELECT * REPLACE ({replace})" if replace else "SELECT *"
    function, column = filters[table]
    return con.execute(f"{select} FROM {table} WHERE {function}({column})").df()


# --- Stream reconciliation (F12) ---

STREAM_RECONCILIATION_SQL = ROOT / "src" / "01c_stream_reconciliation.sql"
_DUCKDB_TYPES = {"binary": "BLOB", "string": "VARCHAR", "timestamp": "TIMESTAMPTZ"}


def build_stream_reconciliation_db(
    events: list[dict], sales: list[tuple], stores: list[tuple], bronze_columns, comparison_only: bool = False,
):
    """``bronze_sales_stream`` from ``events`` (missing columns are NULL), ``silver_sales`` from ``sales`` rows
    ``(sale_date, store_id, product_id, units_sold, net_revenue)`` and ``dim_store`` from ``(store_id, region)``.

    Unless ``comparison_only``, the views of ``01c_stream_reconciliation.sql`` are created (``USE`` and ``GRANT``
    are skipped).
    """
    con = _new_workspace()
    con.execute("CREATE OR REPLACE MACRO unix_millis(ts) AS epoch_ms(ts)")
    con.execute("CREATE OR REPLACE MACRO date_from_unix_date(n) AS DATE '1970-01-01' + CAST(n AS INTEGER)")
    columns = ", ".join(f"{name} {_DUCKDB_TYPES.get(kind, kind)}" for name, kind in bronze_columns)
    con.execute(f"CREATE TABLE bronze_sales_stream ({columns})")
    for event in events:
        names = ", ".join(event)
        con.execute(f"INSERT INTO bronze_sales_stream ({names}) VALUES ({', '.join('?' * len(event))})", list(event.values()))
    con.execute(
        "CREATE TABLE silver_sales (sale_date DATE, store_id VARCHAR, product_id VARCHAR, units_sold INT, net_revenue DOUBLE)")
    for row in sales:
        con.execute("INSERT INTO silver_sales VALUES (?, ?, ?, ?, ?)", list(row))
    con.execute("CREATE TABLE dim_store (store_id VARCHAR, region VARCHAR)")
    for row in stores:
        con.execute("INSERT INTO dim_store VALUES (?, ?)", list(row))
    load_access_functions(con)
    if not comparison_only:
        for statement in split_notebook_statements(STREAM_RECONCILIATION_SQL):
            if not re.match(r"(USE|GRANT)\b", statement):
                con.execute(adapt(statement))
    return con
