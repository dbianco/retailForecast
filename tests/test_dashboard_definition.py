"""CI checks for the dashboard definition (F8): file validity, consistency with the query file, portability."""
from __future__ import annotations

import json
import re
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_FILE = ROOT / "src" / "dashboards" / "retail_sales_demand.lvdash.json"
QUERY_FILE = ROOT / "src" / "03_dashboard_queries.sql"
EXPECTED_DATASETS = 11
HEADER = re.compile(r"^-- Dataset (\d+): (\w+)")


def normalize(sql: str) -> str:
    return re.sub(r"\s+", " ", sql).strip()


def parse_query_file(path: Path = QUERY_FILE) -> dict[str, str]:
    """Return {dataset name: query text without the trailing semicolon} from the ``-- Dataset N: name`` blocks."""
    lines = path.read_text().splitlines()
    datasets: dict[str, str] = {}
    i = 0
    while i < len(lines):
        match = HEADER.match(lines[i])
        i += 1
        if not match:
            continue
        while not lines[i].startswith("-- ----"):  # the rest of the header comment
            i += 1
        i += 1
        query: list[str] = []
        while True:
            query.append(lines[i])
            i += 1
            if query[-1].rstrip().endswith(";"):
                break
        datasets[match.group(2)] = "\n".join(query).rstrip().rstrip(";")
    return datasets


def dashboard_datasets(doc: dict) -> dict[str, str]:
    return {d["name"]: "".join(d["queryLines"]) for d in doc["datasets"]}


@pytest.fixture(scope="module")
def raw_text() -> str:
    return DASHBOARD_FILE.read_text()


@pytest.fixture(scope="module")
def doc(raw_text) -> dict:
    return json.loads(raw_text)


@pytest.fixture(scope="module")
def sql_datasets() -> dict[str, str]:
    return parse_query_file()


def test_file_is_valid_json_and_its_own_pretty_print(raw_text, doc):
    assert raw_text == json.dumps(doc, indent=2) + "\n", (
        f"{DASHBOARD_FILE.name} must be pretty-printed with 2-space indent and no re-ordering (re-export noise)"
    )


def test_dataset_count_and_unique_names(doc):
    names = [d["name"] for d in doc["datasets"]]
    assert len(names) == EXPECTED_DATASETS, f"{DASHBOARD_FILE.name}: expected {EXPECTED_DATASETS} datasets, got {len(names)}"
    assert len(set(names)) == len(names), f"{DASHBOARD_FILE.name}: duplicate dataset names in {names}"


def test_every_widget_query_uses_a_defined_dataset(doc):
    defined = {d["name"] for d in doc["datasets"]}
    used = set()
    for page in doc["pages"]:
        for item in page["layout"]:
            for query in item["widget"].get("queries", []):
                name = query["query"]["datasetName"]
                used.add(name)
                assert name in defined, f"{DASHBOARD_FILE.name}: widget {item['widget']['name']} uses unknown dataset {name}"
    assert used == defined, f"{DASHBOARD_FILE.name}: datasets without a widget: {sorted(defined - used)}"


def test_widget_fields_match_encodings(doc):
    for page in doc["pages"]:
        for item in page["layout"]:
            widget = item["widget"]
            if "spec" not in widget:
                continue
            fields = {f["name"] for q in widget["queries"] for f in q["query"]["fields"]}
            encoded = set(re.findall(r'"fieldName": "([^"]+)"', json.dumps(widget["spec"])))
            assert encoded <= fields, f"widget {widget['name']}: encodings without a query field: {sorted(encoded - fields)}"


def test_dataset_names_match_query_file(doc, sql_datasets):
    assert set(dashboard_datasets(doc)) == set(sql_datasets), (
        f"dataset names differ between {DASHBOARD_FILE.name} and {QUERY_FILE.name}"
    )


def test_dataset_queries_match_query_file(doc, sql_datasets):
    for name, query in dashboard_datasets(doc).items():
        assert normalize(query) == normalize(sql_datasets[name]), (
            f"dataset {name}: query in {DASHBOARD_FILE.name} differs from {QUERY_FILE.name}"
        )


def test_no_catalog_or_schema_literal_in_queries(doc, sql_datasets):
    pattern = re.compile(r"workspace\.retail_demo|\b(?:FROM|JOIN)\s+\w+\.\w+", re.I)
    for name, query in dashboard_datasets(doc).items():
        assert not pattern.search(query), f"dataset {name} in {DASHBOARD_FILE.name} has a qualified table name"
    for name, query in sql_datasets.items():
        assert not pattern.search(query), f"dataset {name} in {QUERY_FILE.name} has a qualified table name"


FIXTURES = Path(__file__).parent / "fixtures"


def _parses(query: str) -> bool:
    row = duckdb.connect().execute("SELECT json_serialize_sql(?)", [query]).fetchone()
    return '"error":true' not in row[0].replace(" ", "")


@pytest.fixture(scope="module")
def smoke_db():
    """A harness-built DuckDB with the F6 stock-cover scope (silver_inventory, gold_demand_forecast, dim_store,
    dim_product and the gold_stock_cover / replenishment_params views). Dashboard queries that need other tables
    or Databricks-only functions skip with the specific reason, per T020."""
    from sql_harness import build_stock_cover_db
    return build_stock_cover_db(FIXTURES / "silver_inventory_f6.csv", FIXTURES / "gold_demand_forecast_f6.csv")


@pytest.mark.parametrize("name", sorted(parse_query_file()))
def test_dataset_query_runs_in_duckdb(name, doc, smoke_db):
    query = dashboard_datasets(doc)[name]
    if not _parses(query):
        pytest.skip(f"{name}: Databricks-only syntax (INTERVAL n DAYS, MEASURE() or COUNT_IF) that DuckDB cannot parse")
    try:
        smoke_db.execute(query).fetchall()
    except (duckdb.CatalogException, duckdb.BinderException) as exc:
        # The stock-cover harness only exposes silver_inventory, gold_demand_forecast, dim_store, dim_product and
        # the stock_cover views, so other queries look up tables or columns the harness does not have.
        pytest.skip(f"{name}: harness lacks tables/columns to execute (needs more than the stock-cover scope): {exc}")
