"""DuckDB harness for src/pipeline/retail_pipeline.sql (F6 research R13; quickstart §3).

It reuses F3's SQL reader from pipeline_harness.py (comment stripping, statement splitting, DATEDIFF translation
and the constraint parser) without changing that file, and adds what the retail pipeline needs:

- `read_files` statements (the bronze streaming tables and the dims) are replaced by fixture tables;
- `CREATE OR REFRESH STREAMING TABLE name (constraints) AS SELECT ... FROM STREAM (x)` becomes
  `CREATE TABLE name AS SELECT * FROM (SELECT ... FROM x) WHERE <every DROP predicate>`, so the real
  expectations run; rows dropped per expectation are counted (`dropped`);
- materialized views and `CREATE TEMPORARY VIEW` become tables, in file order;
- warn-only and `FAIL UPDATE` predicates are evaluated (`violations()`); a `FAIL UPDATE` violation makes
  `run()` raise `ExpectationFailed`, as the pipeline update would fail;
- the two R16 translations (only here): `struct(<alias>.*)` -> `<alias>` (DuckDB turns a table alias into a
  struct of the row) and `get_json_object(` -> `json_extract_string(`.

Anything Databricks-only left after translation (`read_files`, `STREAM`, `${`) fails loudly. No network, no
Databricks. `gold_demand_forecast` is a fixture table in one of three shapes (F4, F4 plus F5's B2B rows, and the
pre-F4 column list); with no rows it is the 00_setup.sql placeholder.
"""
from __future__ import annotations

import itertools
import re
from datetime import date, timedelta
from pathlib import Path

from pipeline_harness import (
    _CONSTRAINT,
    _instance,
    _matching_paren,
    _skip_string,
    _split_top_level,
    parse_statement,
    split_statements,
    strip_comments,
    translate_body,
)

ROOT = Path(__file__).resolve().parents[2]
RETAIL_SQL = ROOT / "src" / "pipeline" / "retail_pipeline.sql"
ALERT_SQL = ROOT / "src" / "05_stock_cover_alert.sql"
DASHBOARD_SQL = ROOT / "src" / "03_dashboard_queries.sql"

_ST = re.compile(r"^CREATE\s+OR\s+REFRESH\s+STREAMING\s+TABLE\s+(\w+)\s*", re.IGNORECASE)
_STREAM_SOURCE = re.compile(r"\bFROM\s+STREAM\s*\(\s*(\w+)\s*\)", re.IGNORECASE)
_STRUCT_STAR = re.compile(r"\bstruct\s*\(\s*(\w+)\s*\.\s*\*\s*\)", re.IGNORECASE)
_GET_JSON = re.compile(r"\bget_json_object\s*\(", re.IGNORECASE)


class ExpectationFailed(AssertionError):
    """A `FAIL UPDATE` expectation was violated: the pipeline update fails."""


def translate_retail(q: str) -> str:
    """F3's translations plus the two R16 translations (research R13)."""
    q = _STRUCT_STAR.sub(r"\1", q)
    q = _GET_JSON.sub("json_extract_string(", q)
    return translate_body(q)


class RetailStatement:
    def __init__(self, kind, name, query, constraints, columns, comment):
        self.kind, self.name, self.query = kind, name, query
        self.constraints = constraints  # {name: (predicate, on_violation or None)}
        self.columns = columns
        self.comment = comment

    def drop_predicates(self):
        return [p for p, action in self.constraints.values() if action and action.upper() == "DROP ROW"]

    def fail_constraints(self):
        return [n for n, (_, action) in self.constraints.items() if action and action.upper() == "FAIL UPDATE"]


def _parse_header(stmt: str, i: int):
    """Constraints, declared columns and comment after the table name; returns them and the query text."""
    constraints, columns, comment = {}, [], None
    if stmt[i] == "(":
        close = _matching_paren(stmt, i)
        for item in _split_top_level(stmt[i + 1:close]):
            cm = _CONSTRAINT.match(item)
            if cm:
                constraints[cm.group(1)] = (cm.group("pred").strip(),
                                            cm.group("action").strip() if cm.group("action") else None)
            else:
                columns.append(item.split()[0])
        i = close + 1
    rest = stmt[i:].lstrip()
    if rest.upper().startswith("COMMENT"):
        j = rest.index("'")
        end = _skip_string(rest, j)
        comment = rest[j + 1:end - 1].replace("''", "'")
        rest = rest[end:].lstrip()
    if not rest.upper().startswith("AS"):
        raise ValueError(f"expected AS: {rest[:80]!r}")
    return constraints, columns, comment, rest[2:].strip()


def parse_retail_statement(stmt: str) -> RetailStatement | None:
    """Translate one statement; None for statements replaced by fixture tables."""
    m = _ST.match(stmt)
    if m:
        if "read_files" in stmt:
            return None  # bronze tables: fixture tables
        constraints, columns, comment, query = _parse_header(stmt, m.end())
        query = _STREAM_SOURCE.sub(r"FROM \1", query)
        return RetailStatement("streaming_table", m.group(1), translate_retail(query), constraints, columns, comment)
    if "read_files" in stmt:
        return None  # dim_store, dim_product, dim_promotion: fixture tables
    st = parse_statement(stmt)  # F3: materialized views and temporary views
    if st is None:
        return None
    query = translate_retail(_original_query(stmt, st.kind))
    return RetailStatement(st.kind, st.name, query, st.constraints, st.columns, st.comment)


def _original_query(stmt: str, kind: str) -> str:
    """The query text of a materialized or temporary view, untranslated."""
    if kind == "temporary_view":
        m = re.match(r"^CREATE\s+TEMPORARY\s+VIEW\s+\w+\s+AS\s+", stmt, re.IGNORECASE)
        return stmt[m.end():]
    m = re.match(r"^CREATE\s+OR\s+REFRESH\s+MATERIALIZED\s+VIEW\s+\w+\s*", stmt, re.IGNORECASE)
    return _parse_header(stmt, m.end())[3]


def load_retail_statements(sql_text: str) -> list[RetailStatement]:
    statements = []
    for raw in split_statements(strip_comments(sql_text)):
        if re.search(r"\$\{", raw):
            raise AssertionError(f"pipeline parameter `${{` is not supported offline: {raw[:80]!r}")
        st = parse_retail_statement(raw)
        if st is None:
            continue
        for leftover in (r"\bread_files\b", r"\bSTREAM\b", r"\$\{"):
            if re.search(leftover, st.query, re.IGNORECASE):
                raise AssertionError(f"untranslated Databricks syntax {leftover!r} in {st.name}")
        statements.append(st)
    return statements


# ---------------------------------------------------------------------------------------------
# Fixture tables
# ---------------------------------------------------------------------------------------------

FIXTURE_TABLES = {
    "bronze_sales": """(
        sale_date DATE, store_id VARCHAR, product_id VARCHAR, units_sold INTEGER, unit_price DOUBLE,
        discount_pct DOUBLE, net_revenue DOUBLE, source_file VARCHAR, ingested_at TIMESTAMP)""",
    "bronze_inventory": """(
        stock_date DATE, store_id VARCHAR, product_id VARCHAR, opening_stock INTEGER, units_received INTEGER,
        units_sold INTEGER, closing_stock INTEGER, is_stockout INTEGER, source_file VARCHAR, ingested_at TIMESTAMP)""",
    "dim_store": """(
        store_id VARCHAR, store_name VARCHAR, city VARCHAR, region VARCHAR, store_format VARCHAR, size_sqm INTEGER,
        open_date DATE)""",
    "dim_product": """(
        product_id VARCHAR, product_name VARCHAR, category VARCHAR, brand VARCHAR, unit_price DOUBLE,
        unit_cost DOUBLE)""",
    "dim_promotion": """(
        promo_id VARCHAR, product_id VARCHAR, region VARCHAR, start_date DATE, end_date DATE, discount_pct DOUBLE)""",
}

# gold_demand_forecast shapes (F4 contract; F5 adds demand_type; pre-F4 = today's notebook before F4, quickstart §3)
FORECAST_F4 = [
    ("sale_date", "DATE"), ("store_id", "VARCHAR"), ("product_id", "VARCHAR"), ("category", "VARCHAR"),
    ("region", "VARCHAR"), ("discount_pct", "DOUBLE"), ("forecast_units", "DOUBLE"), ("forecast_p10", "DOUBLE"),
    ("forecast_p90", "DOUBLE"), ("model_version", "BIGINT"), ("model_version_p10", "BIGINT"),
    ("model_version_p90", "BIGINT"), ("model_set_run_id", "VARCHAR"), ("created_at", "TIMESTAMP"),
]
FORECAST_F5 = FORECAST_F4[:5] + [("demand_type", "VARCHAR")] + FORECAST_F4[5:]
FORECAST_PRE_F4 = [
    ("sale_date", "DATE"), ("store_id", "VARCHAR"), ("product_id", "VARCHAR"), ("category", "VARCHAR"),
    ("region", "VARCHAR"), ("discount_pct", "DOUBLE"), ("forecast_units", "DOUBLE"), ("model_version", "BIGINT"),
    ("created_at", "TIMESTAMP"),
]
FORECAST_SHAPES = {"f4": FORECAST_F4, "f5": FORECAST_F5, "pre_f4": FORECAST_PRE_F4}

LATEST = date(2026, 11, 30)  # the demo's last stock date
RUN_ID = "run-f4"
MODEL_VERSION = 7

STORES = {"S01": ("Palermo", "Buenos Aires", "AMBA"), "S02": ("Unicenter", "Buenos Aires", "AMBA")}
PRODUCTS = {"P001": ("Cola 2.25L", "Beverages"), "P002": ("Potato Chips 150g", "Snacks")}

_database_numbers = itertools.count(1)
_column_types: dict[tuple[str, str], dict[str, str]] = {}  # (forecast shape, fixture table) -> column types


class RetailPipeline:
    """One fresh in-memory database with fixture tables and the translated retail pipeline."""

    def __init__(self, sql_path: Path = RETAIL_SQL, sql_text: str | None = None, forecast_shape: str = "f4"):
        self.sql_text = sql_text if sql_text is not None else Path(sql_path).read_text(encoding="utf-8")
        self.database = f"retail_{next(_database_numbers)}"
        _instance().execute(f"ATTACH ':memory:' AS {self.database}")
        self.con = _instance().cursor()
        self.con.execute(f"USE {self.database}")
        self.con.execute("\n".join(f"CREATE TABLE {t} {cols};" for t, cols in FIXTURE_TABLES.items()))
        self.forecast_shape = forecast_shape
        cols = ", ".join(f"{c} {t}" for c, t in FORECAST_SHAPES[forecast_shape])
        self.con.execute(f"CREATE TABLE gold_demand_forecast ({cols})")
        self.statements: list[RetailStatement] = []
        self.dropped: dict[tuple[str, str], int] = {}

    def close(self):
        self.con.close()
        _instance().execute(f"DETACH DATABASE IF EXISTS {self.database}")

    # -- pipeline -------------------------------------------------------------------------------

    def run(self) -> "RetailPipeline":
        """(Re)create every table and view from the SQL file, in file order, like one pipeline update."""
        self.statements = load_retail_statements(self.sql_text)
        self.dropped = {}
        for st in self.statements:
            if st.kind == "streaming_table":
                staged = f"_staged_{st.name}"
                self.con.execute(f"CREATE OR REPLACE TABLE {staged} AS {st.query}")
                for cname, (pred, action) in st.constraints.items():
                    if action and action.upper() == "DROP ROW":
                        self.dropped[st.name, cname] = self.con.execute(
                            f"SELECT COUNT(*) FROM {staged} WHERE NOT COALESCE(({pred}), FALSE)").fetchone()[0]
                where = " AND ".join(f"COALESCE(({p}), FALSE)" for p in st.drop_predicates()) or "TRUE"
                self.con.execute(f"CREATE OR REPLACE TABLE {st.name} AS SELECT * FROM {staged} WHERE {where}")
            else:
                self.con.execute(f"CREATE OR REPLACE TABLE {st.name} AS {st.query}")
            if st.columns:
                actual = [d[0] for d in self.con.execute(f"SELECT * FROM {st.name} LIMIT 0").description]
                assert actual == st.columns, f"{st.name}: declared {st.columns}, query gives {actual}"
            for cname in st.fail_constraints():
                if self.violations(st.name, cname):
                    raise ExpectationFailed(f"{st.name}: expectation {cname} violated (ON VIOLATION FAIL UPDATE)")
        return self

    def statement(self, name: str) -> RetailStatement:
        return next(st for st in self.statements if st.name == name)

    def violations(self, table: str, constraint: str) -> list[dict]:
        """Rows of `table` for which the expectation predicate is not true (warn-only and FAIL UPDATE)."""
        predicate, _ = self.statement(table).constraints[constraint]
        return self.dicts(table, where=f"NOT COALESCE(({predicate}), FALSE)")

    # -- queries --------------------------------------------------------------------------------

    def dicts(self, table: str, where: str | None = None, order: str | None = None) -> list[dict]:
        sql = f"SELECT * FROM {table}" + (f" WHERE {where}" if where else "") + (f" ORDER BY {order}" if order else "")
        return self.query(sql)

    def query(self, sql: str) -> list[dict]:
        cur = self.con.execute(sql)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]

    def columns(self, sql: str) -> list[str]:
        return [d[0] for d in self.con.execute(f"SELECT * FROM ({sql}) LIMIT 0").description]

    def cover(self) -> dict[tuple[str, str], dict]:
        """gold_stock_cover keyed by (store_id, product_id)."""
        return {(r["store_id"], r["product_id"]): r for r in self.dicts("gold_stock_cover")}

    # -- fixture builders -----------------------------------------------------------------------

    def insert(self, table: str, rows: list[dict]):
        if not rows:
            return
        key = (self.forecast_shape, table)
        types = _column_types.get(key)
        if types is None:
            types = dict(self.con.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_catalog = current_database() AND table_name = ?", [table]).fetchall())
            if table in FIXTURE_TABLES or table == "gold_demand_forecast":
                _column_types[key] = types  # fixture schemas are fixed per forecast shape: look them up once
        cols = list(rows[0])
        select = ", ".join(f"UNNEST(?::{types[c]}[])" for c in cols)
        self.con.execute(f"INSERT INTO {table} ({', '.join(cols)}) SELECT {select}",
                         [[r.get(c) for r in rows] for c in cols])

    def add_dims(self, stores=STORES, products=PRODUCTS):
        self.insert("dim_store", [{"store_id": s, "store_name": n, "city": c, "region": r, "store_format": "Street",
                                   "size_sqm": 1000, "open_date": date(2020, 1, 1)}
                                  for s, (n, c, r) in stores.items()])
        self.insert("dim_product", [{"product_id": p, "product_name": n, "category": c, "brand": "B",
                                     "unit_price": 2.0, "unit_cost": 1.0} for p, (n, c) in products.items()])

    def add_sales(self, rows=None):
        """Small bronze_sales rows that the existing retail statements need (one row per pair on two days)."""
        if rows is None:
            rows = [{"sale_date": LATEST - timedelta(days=d), "store_id": s, "product_id": p, "units_sold": 5 + d,
                     "unit_price": 2.0, "discount_pct": 0.1 if d == 0 else 0.0, "net_revenue": 9.0,
                     "source_file": "sales.csv", "ingested_at": "2026-12-01 06:00:00"}
                    for s in STORES for p in PRODUCTS for d in (0, 1)]
        self.insert("bronze_sales", rows)

    def add_inventory(self, stock: dict[tuple[str, str], int], stock_date: date = LATEST, days: int = 2, **override):
        """bronze_inventory rows: `days` balanced days per pair, the last on `stock_date` with closing `stock`."""
        rows = []
        for (s, p), closing in stock.items():
            for d in range(days - 1, -1, -1):
                row = inventory_row(s, p, stock_date - timedelta(days=d), closing)
                rows.append({**row, **override})
        self.insert("bronze_inventory", rows)

    def add_forecast(self, units: dict[tuple[str, str], list[float]], start: date | None = None,
                     p90: dict[tuple[str, str], list[float | None]] | None = None, run_id: str = RUN_ID,
                     model_version: int = MODEL_VERSION, b2b: bool = False):
        """Retail forecast rows from `start` (default LATEST + 1), one per day in each pair's list.

        p90 defaults to the point forecast (F4 shapes only); `b2b` adds F5 B2B rows (product_id NULL).
        """
        start = start or LATEST + timedelta(days=1)
        names = {c for c, _ in FORECAST_SHAPES[self.forecast_shape]}
        rows = []
        for (s, p), values in units.items():
            highs = (p90 or {}).get((s, p), values)
            for d, (u, h) in enumerate(zip(values, highs)):
                rows.append(forecast_row(s, p, start + timedelta(days=d), u, h, run_id, model_version))
        if b2b:
            assert "demand_type" in names, "B2B rows need the F5 shape"
            for s in STORES:
                for d in range(28):
                    rows.append({**forecast_row(s, None, start + timedelta(days=d), 50.0, 50.0, run_id,
                                                model_version), "category": "Beverages", "discount_pct": None,
                                 "demand_type": "b2b"})
        rows = [{k: v for k, v in r.items() if k in names} for r in rows]
        if "demand_type" in names:
            rows = [{**r, "demand_type": r.get("demand_type", "retail")} for r in rows]
        self.insert("gold_demand_forecast", rows)

    def set_settings(self, old: str, new: str):
        """Edit one literal of the settings view in this harness copy of the SQL (research R6, FR-014)."""
        assert self.sql_text.count(old) == 1, f"{old!r} not found exactly once"
        self.sql_text = self.sql_text.replace(old, new)


def inventory_row(store_id, product_id, stock_date, closing, received=0, sold=0, is_stockout=0):
    return {"stock_date": stock_date, "store_id": store_id, "product_id": product_id,
            "opening_stock": closing - received + sold, "units_received": received, "units_sold": sold,
            "closing_stock": closing, "is_stockout": is_stockout, "source_file": "inventory.csv.gz",
            "ingested_at": "2026-12-01 06:00:00"}


def forecast_row(store_id, product_id, sale_date, units, p90, run_id=RUN_ID, model_version=MODEL_VERSION):
    return {"sale_date": sale_date, "store_id": store_id, "product_id": product_id,
            "category": PRODUCTS.get(product_id, ("", "Beverages"))[1], "region": "AMBA", "discount_pct": 0.0,
            "forecast_units": units, "forecast_p10": None if p90 is None else min(units, p90),
            "forecast_p90": p90, "model_version": model_version, "model_version_p10": model_version,
            "model_version_p90": model_version, "model_set_run_id": run_id, "created_at": "2026-12-01 07:00:00"}


def sql_file_query(path: Path) -> str:
    """The single query of a SQL file (comments stripped, trailing `;` removed), translated for DuckDB."""
    statements = split_statements(strip_comments(Path(path).read_text(encoding="utf-8")))
    assert len(statements) == 1, f"{path}: expected one statement, found {len(statements)}"
    return translate_retail(_unqualify(statements[0]))


def _unqualify(q: str) -> str:
    """Catalog and schema prefixes (`workspace.retail_demo.`) point at the harness database."""
    return re.sub(r"\bworkspace\.retail_demo\.", "", q)


def dashboard_dataset(number: int) -> str:
    """Text of dataset `number` in src/03_dashboard_queries.sql (header comments kept), up to the first code line
    that ends with `;` (a `;` inside a `--` comment line does not end it)."""
    text = DASHBOARD_SQL.read_text(encoding="utf-8")
    header = re.search(rf"^-- Dataset {number}:.*$", text, re.MULTILINE)
    assert header, f"dataset {number} not found"
    lines = text[header.start():].split("\n")
    for i, line in enumerate(lines):
        if not line.lstrip().startswith("--") and line.rstrip().endswith(";"):
            return "\n".join(lines[:i + 1])
    raise AssertionError(f"dataset {number} has no terminating `;`")
