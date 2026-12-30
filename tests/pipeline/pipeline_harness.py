"""DuckDB harness for src/pipeline/crm_pipeline.sql (F3 research R12; quickstart §3).

Imported by conftest.py and the tests.

The real pipeline SQL is read, stripped of `--` comments, split into statements and translated with
one explicit table:

- `CREATE OR REFRESH MATERIALIZED VIEW name [(columns, constraints)] [COMMENT '...'] AS q` and
  `CREATE TEMPORARY VIEW name AS q` become `CREATE OR REPLACE TABLE name AS q` (computed once per
  `run()`, as a pipeline refresh computes them);
- `CREATE OR REFRESH STREAMING TABLE` statements and the `read_files` materialized views
  (`dim_crm_tag`, `dim_crm_industry`) are skipped: fixture tables stand in for them;
- `try_element_at` is a DuckDB macro, `explode(` becomes `unnest(`, and two-argument
  `DATEDIFF(a, b)` becomes `datediff('day', b, a)`.

Anything Databricks-only left after translation (`read_files`, `STREAM`, `${`) fails loudly.
Expectation predicates are kept per view, so tests can evaluate them (`Pipeline.violations`).
Every Pipeline gets its own fresh, empty in-memory database: one DuckDB instance per test session holds
them, each attached under a unique name and detached by `close()`, because opening a DuckDB connection
costs about 30 ms and attaching a database about 1 ms. No network, no Databricks.
"""
from __future__ import annotations

import functools
import itertools
import re
from datetime import datetime, timedelta
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
PIPELINE_SQL = ROOT / "src" / "pipeline" / "crm_pipeline.sql"
PRE_F3_SQL = Path(__file__).resolve().parent / "fixtures" / "crm_pipeline_pre_f3.sql"

MODEL_FOLDER = {"crm.lead": "crm_lead", "res.partner": "res_partner"}

# ---------------------------------------------------------------------------------------------
# SQL reading and translation
# ---------------------------------------------------------------------------------------------


def strip_comments(sql: str) -> str:
    """Remove `--` comments outside single-quoted strings."""
    out, i, quoted = [], 0, False
    while i < len(sql):
        ch = sql[i]
        if quoted:
            out.append(ch)
            if ch == "'":
                if sql[i + 1:i + 2] == "'":
                    out.append("'")
                    i += 1
                else:
                    quoted = False
        elif ch == "'":
            quoted = True
            out.append(ch)
        elif sql.startswith("--", i):
            while i < len(sql) and sql[i] != "\n":
                i += 1
            continue
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def split_statements(sql: str) -> list[str]:
    """Split on statement-ending `;` outside quotes."""
    parts, buf, quoted = [], [], False
    for ch in sql:
        if ch == "'":
            quoted = not quoted
        if ch == ";" and not quoted:
            stmt = "".join(buf).strip()
            if stmt:
                parts.append(stmt)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _matching_paren(text: str, start: int) -> int:
    """Index of the `)` matching the `(` at `start` (quote-aware)."""
    depth, quoted = 0, False
    for i in range(start, len(text)):
        ch = text[i]
        if ch == "'":
            quoted = not quoted
        elif not quoted and ch == "(":
            depth += 1
        elif not quoted and ch == ")":
            depth -= 1
            if depth == 0:
                return i
    raise ValueError(f"unbalanced parenthesis in: {text[start:start + 80]!r}")


def _split_top_level(text: str) -> list[str]:
    parts, buf, depth, quoted = [], [], 0, False
    for ch in text:
        if ch == "'":
            quoted = not quoted
        if not quoted and ch in "([":
            depth += 1
        elif not quoted and ch in ")]":
            depth -= 1
        if ch == "," and depth == 0 and not quoted:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if "".join(buf).strip():
        parts.append("".join(buf).strip())
    return parts


def _skip_string(text: str, i: int) -> int:
    """`text[i]` is an opening quote; return the index just after the closing quote."""
    i += 1
    while i < len(text):
        if text[i] == "'":
            if text[i + 1:i + 2] == "'":
                i += 2
                continue
            return i + 1
        i += 1
    raise ValueError("unterminated string")


def translate_datediff(q: str) -> str:
    out, pos = [], 0
    pattern = re.compile(r"\bDATEDIFF\s*\(", re.IGNORECASE)
    while True:
        m = pattern.search(q, pos)
        if not m:
            out.append(q[pos:])
            return "".join(out)
        open_idx = m.end() - 1
        close_idx = _matching_paren(q, open_idx)
        args = _split_top_level(q[open_idx + 1:close_idx])
        out.append(q[pos:m.start()])
        if len(args) == 2:
            out.append(f"datediff('day', {args[1]}, {args[0]})")
        else:
            out.append(q[m.start():close_idx + 1])
        pos = close_idx + 1


def translate_body(q: str) -> str:
    q = re.sub(r"\bexplode\s*\(", "unnest(", q, flags=re.IGNORECASE)
    return translate_datediff(q)


class Statement:
    def __init__(self, kind, name, query, constraints, columns, comment):
        self.kind, self.name, self.query = kind, name, query
        self.constraints = constraints  # {name: (predicate, on_violation or None)}
        self.columns = columns  # declared column names, in order (may be empty)
        self.comment = comment

    @property
    def duckdb_sql(self) -> str:
        # Materialized once per run, like a pipeline refresh; also keeps DuckDB from re-planning nested views.
        return f"CREATE OR REPLACE TABLE {self.name} AS {self.query}"


_MV = re.compile(r"^CREATE\s+OR\s+REFRESH\s+MATERIALIZED\s+VIEW\s+(\w+)\s*", re.IGNORECASE)
_TV = re.compile(r"^CREATE\s+TEMPORARY\s+VIEW\s+(\w+)\s+AS\s+", re.IGNORECASE)
_ST = re.compile(r"^CREATE\s+OR\s+REFRESH\s+STREAMING\s+TABLE\s+(\w+)", re.IGNORECASE)
_CONSTRAINT = re.compile(
    r"^CONSTRAINT\s+(\w+)\s+EXPECT\s*\((?P<pred>.*)\)\s*(?:ON\s+VIOLATION\s+(?P<action>.+))?$",
    re.IGNORECASE | re.DOTALL)


def parse_statement(stmt: str) -> Statement | None:
    """Translate one statement; None for statements replaced by fixture tables."""
    if _ST.match(stmt):
        return None
    m = _TV.match(stmt)
    if m:
        return Statement("temporary_view", m.group(1), translate_body(stmt[m.end():]), {}, [], None)
    m = _MV.match(stmt)
    if not m:
        raise ValueError(f"unsupported statement: {stmt[:120]!r}")
    name, i = m.group(1), m.end()
    if "read_files" in stmt:
        return None  # dim_crm_tag, dim_crm_industry: fixture tables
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
        raise ValueError(f"expected AS in materialized view {name}: {rest[:80]!r}")
    query = translate_body(rest[2:].strip())
    return Statement("materialized_view", name, query, constraints, columns, comment)


def load_statements(path: Path = PIPELINE_SQL, sql_text: str | None = None) -> list[Statement]:
    text = sql_text if sql_text is not None else Path(path).read_text(encoding="utf-8")
    return list(_load_statements(text))


@functools.lru_cache(maxsize=16)
def _load_statements(text: str) -> tuple[Statement, ...]:
    statements = []
    for raw in split_statements(strip_comments(text)):
        st = parse_statement(raw)
        if st is None:
            continue
        for leftover in (r"\bread_files\b", r"\bSTREAM\b", r"\$\{"):
            if re.search(leftover, st.query, re.IGNORECASE):
                raise AssertionError(f"untranslated Databricks syntax {leftover!r} in {st.name}")
        statements.append(st)
    return tuple(statements)


# ---------------------------------------------------------------------------------------------
# Fixture tables
# ---------------------------------------------------------------------------------------------

FIXTURE_TABLES = {
    "bronze_odoo_crm_lead": """(
        id BIGINT, name VARCHAR, type VARCHAR, partner_id BIGINT, partner_id_name VARCHAR,
        team_id BIGINT, team_id_name VARCHAR, user_id BIGINT, user_id_name VARCHAR,
        stage_id BIGINT, stage_id_name VARCHAR, tag_ids BIGINT[], expected_revenue DOUBLE,
        probability DOUBLE, won_status VARCHAR, active BOOLEAN, lost_reason_id BIGINT,
        lost_reason_id_name VARCHAR, date_open VARCHAR, date_deadline VARCHAR, date_closed VARCHAR,
        city VARCHAR, create_date VARCHAR, write_date VARCHAR, _extracted_at VARCHAR, source_file VARCHAR)""",
    "bronze_odoo_res_partner": """(
        id BIGINT, name VARCHAR, city VARCHAR, country_id BIGINT, country_id_name VARCHAR,
        category_id BIGINT[], email VARCHAR, active BOOLEAN, create_date VARCHAR, write_date VARCHAR,
        _extracted_at VARCHAR, source_file VARCHAR)""",
    "dim_crm_tag": "(tag_id BIGINT, tag_name VARCHAR, store_id VARCHAR)",
    "dim_crm_industry": "(industry_id BIGINT, industry VARCHAR)",
    "dim_store": "(store_id VARCHAR, store_name VARCHAR, region VARCHAR)",
    "gold_daily_sales": "(store_id VARCHAR, sale_date DATE, net_revenue DOUBLE)",
    # data-model.md §3.1: §1 fields + source_file, source_modified_at, _ingested_at
    "bronze_odoo_ids": """(
        row_type VARCHAR, snapshot_id VARCHAR, model VARCHAR, started_at VARCHAR, expected_count BIGINT,
        actual_count BIGINT, id BIGINT, _extracted_at VARCHAR, source_file VARCHAR,
        source_modified_at TIMESTAMP, _ingested_at TIMESTAMP)""",
    # data-model.md §3.2: §2 fields + source_file, source_modified_at
    "bronze_odoo_snapshot_approvals": """(
        snapshot_id VARCHAR, model VARCHAR, approved_at VARCHAR, approved_by VARCHAR, reason VARCHAR,
        source_file VARCHAR, source_modified_at TIMESTAMP)""",
}
BRONZE_TABLES = tuple(FIXTURE_TABLES)
_FIXTURE_TYPES: dict[str, dict[str, str]] = {}  # column -> DuckDB type per fixture table, read once per session

BASE_WRITE = "2026-12-01 10:00:00"
EXTRACTED = "2026-12-01T12:00:00+00:00"


def stamp_of(started_at: str) -> str:
    return datetime.strptime(started_at, "%Y-%m-%d %H:%M:%S").strftime("%Y%m%dT%H%M%SZ")


def snapshot_id_for(model: str, started_at: str) -> str:
    return f"{MODEL_FOLDER[model]}_ids_{stamp_of(started_at)}"


def shift(ts: str, minutes: float) -> str:
    return (datetime.strptime(ts, "%Y-%m-%d %H:%M:%S") + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")


@functools.cache
def _instance() -> duckdb.DuckDBPyConnection:
    """The session's DuckDB instance; it holds no tables itself, only the databases Pipelines attach."""
    con = duckdb.connect(":memory:")
    con.execute("SET threads = 1")  # tiny fixture data: parallelism only adds overhead
    return con


_database_numbers = itertools.count(1)


class Pipeline:
    """One fresh in-memory database with fixture tables and the translated pipeline views."""

    def __init__(self, sql_path: Path = PIPELINE_SQL):
        self.sql_path = Path(sql_path)
        self.sql_text = self.sql_path.read_text(encoding="utf-8")
        self.database = f"pipeline_{next(_database_numbers)}"
        _instance().execute(f"ATTACH ':memory:' AS {self.database}")
        self.con = _instance().cursor()  # its own connection: USE, transactions and prepared state are per test
        self.con.execute(f"USE {self.database}")
        self.con.execute("CREATE OR REPLACE MACRO try_element_at(a, i) AS a[i];\n"
                         + "\n".join(f"CREATE TABLE {table} {columns};" for table, columns in FIXTURE_TABLES.items()))
        self.statements: list[Statement] = []
        self._types: dict[str, dict[str, str]] = {}
        self._approval_uploads = itertools.count(1)

    def close(self):
        """Close this Pipeline's connection and drop its database."""
        self.con.close()
        _instance().execute(f"DETACH DATABASE IF EXISTS {self.database}")

    # -- pipeline -------------------------------------------------------------------------------

    def run(self) -> "Pipeline":
        """(Re)create every view from the SQL file, in file order."""
        self.statements = load_statements(sql_text=self.sql_text)
        for st in self.statements:
            self.con.execute(st.duckdb_sql)
            if st.columns:  # a declared column list must name the query's columns, in order
                actual = [d[0] for d in self.con.execute(f"SELECT * FROM {st.name} LIMIT 0").description]
                assert actual == st.columns, f"{st.name}: declared {st.columns}, query gives {actual}"
        return self

    def statement(self, name: str) -> Statement:
        return next(st for st in self.statements if st.name == name)

    def add_settings_row(self, effective_from: str, max_removal_share: float, clock_margin_minutes: int):
        """Append a row to the crm_reconcile_settings VALUES list (as an operator would, research R16)."""
        anchor = "\n) AS s (effective_from"
        assert self.sql_text.count(anchor) == 1, "crm_reconcile_settings VALUES list not found"
        row = f",\n  (TIMESTAMP '{effective_from}', {max_removal_share}, {clock_margin_minutes})"
        self.sql_text = self.sql_text.replace(anchor, row + anchor)

    # -- queries --------------------------------------------------------------------------------

    def rows(self, table: str, columns: str = "*", where: str | None = None) -> list[tuple]:
        """Rows in a deterministic order (ORDER BY every column)."""
        sql = f"SELECT {columns} FROM {table}" + (f" WHERE {where}" if where else "") + " ORDER BY ALL"
        return self.con.execute(sql).fetchall()

    def dicts(self, table: str, where: str | None = None, order: str | None = None) -> list[dict]:
        sql = f"SELECT * FROM {table}" + (f" WHERE {where}" if where else "") + (f" ORDER BY {order}" if order else "")
        cur = self.con.execute(sql)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]

    def ids(self, table: str, column: str) -> set:
        return {r[0] for r in self.con.execute(f"SELECT {column} FROM {table}").fetchall()}

    def status(self) -> dict[str, dict]:
        """crm_reconcile_snapshot_status keyed by snapshot_id."""
        return {r["snapshot_id"]: r for r in self.dicts("crm_reconcile_snapshot_status")}

    def statuses(self) -> dict[str, str]:
        return {k: v["status"] for k, v in self.status().items()}

    def violations(self, view: str, constraint: str) -> list[dict]:
        """Rows of `view` for which the expectation predicate is not true."""
        predicate, _ = self.statement(view).constraints[constraint]
        return self.dicts(view, where=f"NOT COALESCE(({predicate}), FALSE)")

    # -- fixture builders -----------------------------------------------------------------------

    def insert(self, table: str, rows: list[dict]):
        """Insert rows (dicts with the same keys) column-wise, one list parameter per column (fast)."""
        if not rows:
            return
        if table not in self._types:
            if table in _FIXTURE_TYPES:  # fixture tables have the same FIXTURE_TABLES columns in every Pipeline
                self._types[table] = _FIXTURE_TYPES[table]
            else:
                self._types[table] = dict(self.con.execute(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_catalog = current_database() AND table_name = ?", [table]).fetchall())
                if table in FIXTURE_TABLES:
                    _FIXTURE_TYPES[table] = self._types[table]
        types = self._types[table]
        cols = list(rows[0])
        select = ", ".join(f"UNNEST(?::{types[c]}[])" for c in cols)
        self.con.execute(f"INSERT INTO {table} ({', '.join(cols)}) SELECT {select}",
                         [[r.get(c) for r in rows] for c in cols])

    def add_lead(self, id, write_date=BASE_WRITE, extracted_at=EXTRACTED, **fields):
        self.insert("bronze_odoo_crm_lead", [self._lead(id, write_date, extracted_at, **fields)])

    def _lead(self, id, write_date=BASE_WRITE, extracted_at=EXTRACTED, **fields):
        row = {
            "id": id, "name": f"Opportunity {id}", "type": "opportunity", "partner_id": 8,
            "partner_id_name": "Beta Hotels", "team_id": 1, "team_id_name": "B2B", "user_id": 2,
            "user_id_name": "Ana", "stage_id": 1, "stage_id_name": "New", "tag_ids": [],
            "expected_revenue": 1000.0, "probability": 10.0, "won_status": "pending", "active": True,
            "lost_reason_id": None, "lost_reason_id_name": None, "date_open": "2026-10-01 09:00:00",
            "date_deadline": "2026-12-31", "date_closed": None, "city": "Cordoba",
            "create_date": write_date, "write_date": write_date, "_extracted_at": extracted_at,
            "source_file": f"crm_lead_{id}.jsonl",
        }
        row.update(fields)
        return row

    def add_leads(self, ids, write_date=BASE_WRITE, extracted_at=EXTRACTED, **fields):
        """One version per id; extra fields apply to every row."""
        self.insert("bronze_odoo_crm_lead", [self._lead(i, write_date, extracted_at, **fields) for i in ids])

    def add_company(self, id, write_date=BASE_WRITE, extracted_at=EXTRACTED, **fields):
        self.add_companies([id], write_date, extracted_at, **fields)

    def add_companies(self, ids, write_date=BASE_WRITE, extracted_at=EXTRACTED, **fields):
        self.insert("bronze_odoo_res_partner", [self._company(i, write_date, extracted_at, **fields) for i in ids])

    def _company(self, id, write_date=BASE_WRITE, extracted_at=EXTRACTED, **fields):
        row = {
            "id": id, "name": f"Company {id}", "city": "Cordoba", "country_id": 10,
            "country_id_name": "Argentina", "category_id": [1], "email": None, "active": True,
            "create_date": write_date, "write_date": write_date, "_extracted_at": extracted_at,
            "source_file": f"res_partner_{id}.jsonl",
        }
        row.update(fields)
        return row

    def add_snapshot(self, model, started_at, ids, uploaded_at=None, source_file=None, drop_end_row=False,
                     override=None, end_override=None, snapshot_id=None, extracted_at=None):
        """Rows shaped like data-model.md §1 Id snapshot plus §3.1 source_file / source_modified_at.

        `override` changes fields on every row; `end_override` only on the end row.
        Returns the snapshot id.
        """
        ids = sorted(ids)
        sid = snapshot_id or snapshot_id_for(model, started_at)
        uploaded_at = uploaded_at or shift(started_at, 1)
        source_file = source_file or (f"/Volumes/workspace/retail_demo/raw/odoo_reconcile/snapshots/"
                                      f"{MODEL_FOLDER.get(model, 'x')}/{sid}.jsonl")
        meta = {"snapshot_id": sid, "model": model, "started_at": started_at, "expected_count": len(ids),
                "actual_count": len(ids), "_extracted_at": extracted_at or started_at.replace(" ", "T") + "+00:00",
                "source_file": source_file, "source_modified_at": uploaded_at,
                "_ingested_at": shift(uploaded_at, 5)}
        rows = [{"row_type": "id", **meta, "id": i} for i in ids]
        if not drop_end_row:
            rows.append({"row_type": "end", **meta, "id": None, **(end_override or {})})
        if override:
            rows = [{**r, **override} for r in rows]
        self.insert("bronze_odoo_ids", rows)
        return sid

    def add_approval(self, snapshot_id, model=None, approved_at="2026-12-24 09:15:00", approved_by="operator",
                     reason="reviewed", source_file=None, uploaded_at=None):
        """Row shaped like data-model.md §2 Snapshot approval plus §3.2 source_file and source_modified_at.

        uploaded_at (source_modified_at) defaults to a fixed day plus one second per add_approval call of this
        Pipeline, so approvals upload in call order; it only breaks ties of equal approved_at (data-model §4.5).
        """
        if model is None:
            model = "crm.lead" if snapshot_id.startswith("crm_lead") else "res.partner"
        if uploaded_at is None:
            uploaded_at = shift("2026-12-01 00:00:00", next(self._approval_uploads) / 60)
        self.insert("bronze_odoo_snapshot_approvals", [{
            "snapshot_id": snapshot_id, "model": model, "approved_at": approved_at, "approved_by": approved_by,
            "reason": reason,
            "source_file": source_file or f"/Volumes/x/odoo_reconcile/approvals/approve_{snapshot_id}.jsonl",
            "source_modified_at": uploaded_at,
        }])

    def bronze_snapshot(self) -> dict[str, list[tuple]]:
        return {t: self.rows(t) for t in BRONZE_TABLES}


# Baseline (quickstart §3): open, won, archived lost and one `lead`; companies, one referenced by an
# open opportunity; tags linking opportunities to stores; industries; stores; retail sales.
BASELINE_LEADS = {
    41: dict(partner_id=7, partner_id_name="Acme Foods", tag_ids=[1], won_status="pending"),
    42: dict(partner_id=8, partner_id_name="Beta Hotels", tag_ids=[1], won_status="won", stage_id_name="Won",
             probability=100.0, expected_revenue=5000.0, date_closed="2026-11-15 12:00:00"),
    43: dict(partner_id=9, partner_id_name="Gamma Cafe", tag_ids=[2], won_status="lost", active=False,
             lost_reason_id=3, lost_reason_id_name="Too expensive", date_closed="2026-11-20 12:00:00"),
    44: dict(partner_id=9, partner_id_name="Gamma Cafe", tag_ids=[2], type="lead"),
    45: dict(partner_id=8, partner_id_name="Beta Hotels", tag_ids=[1, 3], won_status="won", stage_id_name="Won",
             probability=100.0, expected_revenue=2500.0, date_closed="2026-11-25 12:00:00"),
}
BASELINE_COMPANIES = {
    7: dict(name="Acme Foods", category_id=[1]),
    8: dict(name="Beta Hotels", category_id=[2]),
    9: dict(name="Gamma Cafe", category_id=[], active=False),
}


def load_baseline(p: Pipeline):
    leads = [p._lead(i, **fields) for i, fields in BASELINE_LEADS.items()]
    # an older version of 41: latest-version logic must keep only the newer one
    leads.append(p._lead(41, write_date="2026-11-01 08:00:00", extracted_at="2026-11-01T09:00:00+00:00",
                         partner_id=7, partner_id_name="Acme Foods", tag_ids=[1], expected_revenue=1.0))
    p.insert("bronze_odoo_crm_lead", leads)
    p.insert("bronze_odoo_res_partner", [p._company(i, **fields) for i, fields in BASELINE_COMPANIES.items()])
    p.insert("dim_crm_tag", [{"tag_id": 1, "tag_name": "S01 Centro", "store_id": "S01"},
                             {"tag_id": 2, "tag_name": "S02 Norte", "store_id": "S02"},
                             {"tag_id": 3, "tag_name": "VIP", "store_id": None}])
    p.insert("dim_crm_industry", [{"industry_id": 1, "industry": "Restaurant"},
                                  {"industry_id": 2, "industry": "Hotel"}])
    p.insert("dim_store", [{"store_id": "S01", "store_name": "Centro", "region": "Capital"},
                           {"store_id": "S02", "store_name": "Norte", "region": "Capital"}])
    p.insert("gold_daily_sales", [{"store_id": s, "sale_date": d, "net_revenue": v}
                                  for s in ("S01", "S02")
                                  for d, v in (("2026-11-03", 100.0), ("2026-11-20", 50.5), ("2026-10-10", 70.0))])
