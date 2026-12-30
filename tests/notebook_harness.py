"""Offline runner for src/04_demand_forecast.py with in-memory stand-ins for Spark, dbutils and MLflow.

The notebook source is executed as written (only `# MAGIC` markdown lines are dropped). Tables come
from tests/fixtures plus an in-memory gold_crm_opportunities frame; every MLflow, registry and table
call is recorded in a NotebookRun. Nothing here talks to Databricks, MLflow or Odoo.
"""
from __future__ import annotations

import sys
import types
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
NOTEBOOK = REPO / "src" / "04_demand_forecast.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
IDS = {"store_id": str, "product_id": str, "promo_id": str}
SCHEMA = "workspace.retail_demo"
UNIT_PRICES = {"P1": 2.0, "P2": 3.0, "P3": 1.5}
# The fixture has fewer known rows than the notebook's 1,000-row signature sample; only that call is adapted.
_SAMPLE = "known.sample(1000, random_state=1)"
_SAMPLE_FIXTURE = "known.sample(min(1000, len(known)), random_state=1)"

# gold_crm_opportunities as it is before the F5 pipeline change (T032): no B2B columns.
CRM_COLUMNS_BEFORE_F5 = ["opportunity_id", "opportunity_name", "customer_id", "customer_name", "industry", "store_id",
                         "store_name", "region", "team_name", "salesperson", "stage", "status", "expected_revenue",
                         "probability", "weighted_revenue", "opened_date", "expected_close_date", "closed_date",
                         "days_to_close", "lost_reason"]
CRM_COLUMNS_F5 = CRM_COLUMNS_BEFORE_F5 + ["b2b_category", "contract_start_date", "contract_end_date", "active"]


@dataclass
class NotebookRun:
    events: list = field(default_factory=list)       # ordered: ("run", name), ("model", name), ("alias", name), ("table", name)
    params: dict = field(default_factory=dict)       # (run_id, key) -> value
    metrics: dict = field(default_factory=dict)
    tags: dict = field(default_factory=dict)
    tables: dict = field(default_factory=dict)       # short table name -> written pandas frame
    with_columns: list = field(default_factory=list)
    column_changes: dict = field(default_factory=dict)  # withColumn name -> (values before, values after)
    sql: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    printed: list = field(default_factory=list)
    run_names: dict = field(default_factory=dict)    # run_id -> run name
    current: str | None = None

    def run_id(self, name: str) -> str:
        return next(rid for rid, n in self.run_names.items() if n == name)

    def of_run(self, kind: str, name: str) -> dict:
        rid = self.run_id(name)
        return {k: v for (r, k), v in getattr(self, kind).items() if r == rid}

    def first(self, kind: str) -> int:
        return next(i for i, e in enumerate(self.events) if e[0] == kind)

    @property
    def forecast(self) -> pd.DataFrame:
        return self.tables["gold_demand_forecast"]


def _read(name, dates=()):
    return pd.read_csv(FIXTURES / f"{name}.csv", dtype=IDS, parse_dates=list(dates))


def crm_table(rows: list[dict], columns=CRM_COLUMNS_F5) -> pd.DataFrame:
    """A gold_crm_opportunities frame with `columns`; dates as python dates or None, as toPandas() gives."""
    df = pd.DataFrame(rows, columns=columns)
    for c in ("closed_date", "contract_start_date", "contract_end_date", "opened_date", "expected_close_date"):
        if c in df.columns:
            df[c] = pd.to_datetime(df[c]).dt.date.astype(object).where(df[c].notna(), None)
    return df


def _modules(rec: NotebookRun, failing: set[str]) -> dict:
    class Run:
        def __init__(self, run_name=None, run_id=None):
            if run_id is None:
                run_id = f"run-{len(rec.run_names)}-{run_name}"
                rec.run_names[run_id] = run_name
                rec.events.append(("run", run_name))
            self.info = types.SimpleNamespace(run_id=run_id)

        def __enter__(self):
            rec.current = self.info.run_id
            return self

        def __exit__(self, *exc):
            rec.current = None
            return False

    def put(kind, values):
        assert rec.current is not None, f"{kind} logged outside an MLflow run"
        for k, v in values.items():
            key = (rec.current, k)
            if kind == "params" and key in rec.params and rec.params[key] != v:
                raise AssertionError(f"param {k} logged twice with different values")
            getattr(rec, kind)[key] = v

    versions: dict[str, int] = {}

    def log_model(model, name, signature, input_example, registered_model_name, serialization_format):
        versions[registered_model_name] = versions.get(registered_model_name, 0) + 1
        rec.events.append(("model", registered_model_name))
        return types.SimpleNamespace(registered_model_version=str(versions[registered_model_name]))

    class Client:
        def set_model_version_tag(self, name, version, key, value):
            rec.events.append(("version_tag", name))

        def set_registered_model_alias(self, name, alias, version):
            rec.events.append(("alias", name))

    mlflow = types.ModuleType("mlflow")
    mlflow.set_experiment = lambda *a, **k: None
    mlflow.set_registry_uri = lambda *a, **k: None
    mlflow.start_run = lambda run_name=None, run_id=None: Run(run_name, run_id)
    mlflow.log_params = lambda d: put("params", d)
    mlflow.log_metrics = lambda d: put("metrics", d)
    mlflow.set_tag = lambda k, v: put("tags", {k: v})
    mlflow.log_table = lambda df, name: None
    mlflow.sklearn = types.SimpleNamespace(log_model=log_model)
    mlflow.MlflowClient = Client
    mlflow_models = types.ModuleType("mlflow.models")
    mlflow_models.infer_signature = lambda x, y: None

    class Col:
        """A column expression evaluated on a pandas frame with Spark value semantics.

        SQL NULL is None and float NaN stays NaN, so a NaN -> NULL rewrite is visible in the written frame.
        """

        def __init__(self, name, out=None, fn=None):
            self.name, self.out = name, out or name
            self.fn = fn or (lambda df, n=name: df[n].astype(object))

        def alias(self, new):
            return Col(self.name, new, self.fn)

        def cast(self, *a):
            return self

        def evaluate(self, df) -> pd.Series:
            return self.fn(df)

    class When(Col):
        def __init__(self, cond, value, other=None):
            self.cond, self.value, self.other = cond, value, other
            super().__init__("when", fn=self._apply)

        def otherwise(self, other):
            return When(self.cond, self.value, other)

        def _apply(self, df):
            assert self.other is not None, "when() without otherwise()"
            mask = self.cond.evaluate(df).astype(bool)
            return self.value.evaluate(df).where(mask, self.other.evaluate(df))

    def lit(v):
        return Col("lit", fn=lambda df: pd.Series([v] * len(df), index=df.index, dtype=object))

    def isnan(n):
        # Spark isnan: True only for float NaN; NULL (None) is not NaN.
        return Col(n, fn=lambda df: df[n].map(lambda x: isinstance(x, float) and x != x).astype(object))

    functions = types.ModuleType("pyspark.sql.functions")
    functions.col = lambda n: Col(n)
    functions.lit = lit
    functions.isnan = isnan
    functions.when = lambda cond, val: When(cond, val)
    pyspark = types.ModuleType("pyspark")
    pyspark_sql = types.ModuleType("pyspark.sql")
    pyspark_sql.functions = functions
    pyspark.sql = pyspark_sql

    # forecast_lib functions named in `failing` raise, to check what the notebook does on a B2B failure.
    # "name" raises on the first call; "name#n" lets the first n-1 calls through and raises on call n.
    import forecast_lib
    lib = types.ModuleType("forecast_lib")
    lib.__dict__.update({k: v for k, v in vars(forecast_lib).items() if not k.startswith("__")})
    for spec in failing:
        name, _, nth = spec.partition("#")
        real, calls = getattr(forecast_lib, name), [0]

        def boom(*a, _name=name, _nth=int(nth or 1), _real=real, _calls=calls, **k):
            _calls[0] += 1
            if _calls[0] == _nth:
                raise RuntimeError(f"simulated failure in {_name}")
            return _real(*a, **k)
        setattr(lib, name, boom)

    return {"mlflow": mlflow, "mlflow.models": mlflow_models, "pyspark": pyspark, "pyspark.sql": pyspark_sql,
            "pyspark.sql.functions": functions, "forecast_lib": lib, "_Col": Col}


def run_notebook(crm: pd.DataFrame | None, failing: set[str] = frozenset()) -> NotebookRun:
    """Execute the notebook on the fixture tables. crm=None means gold_crm_opportunities does not exist.

    Raises whatever the notebook raises; the NotebookRun recorded so far is attached as `exc.notebook_run`.
    """
    rec = NotebookRun()
    mods = _modules(rec, set(failing))
    Col = mods.pop("_Col")
    tables = {
        "silver_sales": _read("sales", ["sale_date"]),
        "dim_store": _read("stores"),
        "dim_product": _read("products"),
        "dim_promotion": _read("promotions", ["start_date", "end_date"]),
    }
    # The shared fixture has no prices; the B2B price step needs dim_product.unit_price and silver_sales.net_revenue.
    tables["dim_product"]["unit_price"] = tables["dim_product"]["product_id"].map(UNIT_PRICES)
    sales = tables["silver_sales"]
    sales["net_revenue"] = sales["units_sold"] * sales["product_id"].map(UNIT_PRICES)
    sales["sale_date"] = sales["sale_date"].dt.date  # Spark DATE -> python date, as toPandas() gives
    if crm is not None:
        tables["gold_crm_opportunities"] = crm

    class Frame:
        def __init__(self, df):
            self.df = df

        @property
        def columns(self):
            return list(self.df.columns)

        def select(self, *cols):
            cols = [c if isinstance(c, Col) else Col(c) for c in cols]
            return Frame(self.df[[c.name for c in cols]].rename(columns={c.name: c.out for c in cols}))

        def withColumn(self, name, col):
            rec.with_columns.append(name)
            df = self.df.copy()
            df[name] = col.evaluate(df)
            rec.column_changes[name] = (self.df[name].copy() if name in self.df.columns else None, df[name].copy())
            return Frame(df)

        def toPandas(self):
            return self.df.copy()

        def groupBy(self, *a):
            return types.SimpleNamespace(sum=lambda *c: types.SimpleNamespace(orderBy=lambda *o: None))

        @property
        def write(self):
            frame = self

            class Writer:
                def mode(self, m):
                    assert m == "overwrite"
                    return self

                def option(self, k, v):
                    return self

                def saveAsTable(self, name):
                    short = name.split(".")[-1]
                    rec.events.append(("table", short))
                    rec.tables[short] = frame.df.copy()

            return Writer()

    def short(name):
        assert name.startswith(SCHEMA + "."), name
        return name.split(".")[-1]

    class Catalog:
        def tableExists(self, name):
            return short(name) in tables or short(name) in rec.tables

    class Spark:
        catalog = Catalog()

        def table(self, name):
            s = short(name)
            if s in tables:
                return Frame(tables[s])
            if s in rec.tables:
                return Frame(rec.tables[s])
            raise LookupError(f"TABLE_OR_VIEW_NOT_FOUND: {name}")

        def sql(self, q):
            rec.sql.append(q)
            return types.SimpleNamespace(first=lambda: ["offline@example.invalid"])

        def createDataFrame(self, df):
            return Frame(df)

    widgets = types.SimpleNamespace(text=lambda *a: None,
                                    get=lambda k: {"catalog": "workspace", "schema": "retail_demo"}[k])
    dbutils = types.SimpleNamespace(widgets=widgets, library=types.SimpleNamespace(restartPython=lambda: None))

    source = NOTEBOOK.read_text(encoding="utf-8")
    assert source.count(_SAMPLE) == 1, "the notebook's signature sample changed; update the harness"
    code = "\n".join(ln for ln in source.replace(_SAMPLE, _SAMPLE_FIXTURE).splitlines() if not ln.startswith("# MAGIC"))

    saved = {k: sys.modules.get(k) for k in mods}
    sys.modules.update(mods)
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            env = {"__name__": "__main__", "spark": Spark(), "dbutils": dbutils, "display": lambda *a: None,
                   "print": lambda *a, **k: rec.printed.append(" ".join(str(x) for x in a))}
            try:
                exec(compile(code, str(NOTEBOOK), "exec"), env)
            except BaseException as exc:
                exc.notebook_run = rec
                raise
            finally:
                rec.warnings = [str(w.message) for w in caught if issubclass(w.category, UserWarning)]
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    return rec
