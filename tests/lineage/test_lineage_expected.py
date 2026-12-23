"""F17 drift check: the expected lists of the walkthrough still match the SQL definitions and the code that names them.

The object graph comes from every ``CREATE`` of a table or view in ``src/**/*.sql``. Objects built from Python are added by
hand. Every code file that names a traced object must be classified below, so a new consumer file fails the test.

Limit: a new object written by an already classified Python file is not detected, nor is anything outside the scanned
folders (a Genie space, something made in the workspace UI). This says nothing about what Databricks records.
"""
from __future__ import annotations

import re

import pytest
from sql_harness import ROOT, split_statements

DATA_MODEL = ROOT / "specs" / "018-uc-lineage-walkthrough" / "data-model.md"
STREAM, DAILY, PRODUCT = "bronze_sales_stream", "gold_daily_sales", "dim_product"

# Built from Python: name -> (parents, the file that builds it). The stream table reads the topic, so it has no parent.
BUILT_FROM_PYTHON = {
    STREAM: (set(), "src/pipeline/retail_stream_pipeline.py"),
    "dim_product_catalog": ({PRODUCT}, "src/07_catalog_vector_index.py"),
    "dim_product_embedding": ({"dim_product_catalog"}, "src/07_catalog_vector_index.py"),
    "dim_product_catalog_index": ({"dim_product_catalog"}, "src/07_catalog_vector_index.py"),
}

SCANNED_FOLDERS = ("src", "apps", "scripts", "observability", "stream", "serving", "odoo", "adapters")
SCANNED_SUFFIXES = {".py", ".sql", ".json", ".yml", ".yaml"}
SKIPPED_FOLDERS = {"build", "node_modules", "__pycache__", "tmp", "extract"}

BUILDS = {
    "src/pipeline/retail_pipeline.sql",
    "src/pipeline/crm_pipeline.sql",
    "src/pipeline/retail_stream_pipeline.py",
    "src/01c_stream_reconciliation.sql",
    "src/02_metric_view.sql",
    "src/05_stock_cover.sql",
    "src/07_catalog_vector_index.py",
}
PYTHON_WRITERS_AND_LOCAL_COPIES = {
    "src/01b_stream_ingest.py",
    "src/04_demand_forecast.py",
    "src/08_build_feature_table.py",
    "src/stream_ingest_lib.py",
}
ONLY_READS = {
    "apps/catalog_search/backends.py",
    "apps/catalog_search/settings.py",
    "apps/forecast_review/lakehouse.py",
    "observability/local/exporters/lag_exporter.py",
    "src/01d_stream_observer_grants.sql",
    "src/03_dashboard_queries.sql",
    "src/05b_low_cover_alert.sql",
    "src/05c_apply_access.sql",
    "src/05c_apply_access_open.sql",
    "src/07_catalog_documents.sql",
    "src/09_crm_ai_setup.sql",
    "src/10_lineage_walkthrough.sql",
    "src/dashboards/retail_sales_demand.lvdash.json",
    "src/11_metrics_export.py",
    "src/stream_lag_lib.py",
    "src/stream_reconcile_lib.py",
    "src/stream_reconcile_local.py",
}
CLASSIFIED = BUILDS | PYTHON_WRITERS_AND_LOCAL_COPIES | ONLY_READS

_CREATE = re.compile(
    r"\bCREATE\s+(?:OR\s+(?:REPLACE|REFRESH)\s+)?(?:STREAMING\s+TABLE|MATERIALIZED\s+VIEW|TABLE|VIEW)\s+"
    r"(?:IF\s+NOT\s+EXISTS\s+)?([\w.${}]+)", re.I)
_READ = re.compile(r"\b(?:FROM|JOIN)\s+(?:STREAM\s*\(\s*)?([\w.${}]+)", re.I)
_METRIC_SOURCE = re.compile(r"^\s*source:\s*([\w.${}]+)", re.M)


def _short(name: str) -> str:
    return name.split(".")[-1].lower()


def object_graph() -> dict[str, set[str]]:
    """``{object: its parents}``; an object created in two files keeps the union of parents."""
    definitions = []
    for path in sorted((ROOT / "src").rglob("*.sql")):
        for statement in split_statements(path.read_text()):
            created = _CREATE.search(statement)
            if created:
                definitions.append((_short(created.group(1)), statement[created.end():]))
    known = {name for name, _ in definitions} | set(BUILT_FROM_PYTHON)
    graph = {name: set(parents) for name, (parents, _) in BUILT_FROM_PYTHON.items()}
    for name, body in definitions:
        sources = _READ.findall(body) + _METRIC_SOURCE.findall(body)
        graph.setdefault(name, set()).update({_short(s) for s in sources} & known - {name})
    return graph


def closure(graph: dict[str, set[str]], start: str, *, upstream: bool = False) -> set[str]:
    found, pending = set(), [start]
    while pending:
        node = pending.pop()
        neighbours = graph.get(node, set()) if upstream else {child for child, parents in graph.items() if node in parents}
        pending += neighbours - found
        found |= neighbours
    return found - {start}


def expected_lists() -> dict[str, dict[str, set[str]]]:
    """The table "Expected lists" of ``data-model.md``; names that end in ``*`` (models) are skipped."""
    section = DATA_MODEL.read_text().split("## Expected lists")[1]
    lists = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and cells[0].startswith("`"):
            start = re.findall(r"`([^`]+)`", cells[0])[0]
            recorded, possible, absent = ({n for n in re.findall(r"`([^`]+)`", c) if not n.endswith("*")} for c in cells[1:])
            lists[start] = {"recorded": recorded, "possible": possible, "absent": absent}
    return lists


def traced_names() -> set[str]:
    graph = object_graph()
    return ({STREAM, DAILY, PRODUCT} | closure(graph, STREAM) | closure(graph, DAILY, upstream=True)
            | closure(graph, PRODUCT))


def naming(files: dict[str, str], names: set[str]) -> set[str]:
    pattern = re.compile(r"\b(?:" + "|".join(sorted(names)) + r")\b")
    return {path for path, text in files.items() if pattern.search(text)}


def unclassified(files: dict[str, str], names: set[str]) -> set[str]:
    return naming(files, names) - CLASSIFIED


def code_files() -> dict[str, str]:
    files = {}
    for folder in SCANNED_FOLDERS:
        for path in (ROOT / folder).rglob("*"):
            parts = path.relative_to(ROOT).parts
            if any(p in SKIPPED_FOLDERS or p.startswith(".") for p in parts):
                continue
            if path.suffix in SCANNED_SUFFIXES and path.is_file():
                files[path.relative_to(ROOT).as_posix()] = path.read_text(errors="ignore")
    return files


@pytest.mark.parametrize("name, built_in", sorted((n, f) for n, (_, f) in BUILT_FROM_PYTHON.items()))
def test_python_builder_still_names_its_object(name, built_in):
    assert re.search(rf"\b{name}\b", (ROOT / built_in).read_text())


@pytest.mark.parametrize("start, upstream", [(STREAM, False), (DAILY, True), (PRODUCT, False)])
def test_expected_lists_match_the_definitions(start, upstream):
    expected = expected_lists()[start]
    found = closure(object_graph(), start, upstream=upstream)
    # "file locations" behind the upstream trace are not objects, so they carry no name in the table
    assert found == expected["recorded"] | expected["possible"]
    assert not found & expected["absent"]


def test_every_file_that_names_a_traced_object_is_classified():
    assert unclassified(code_files(), traced_names()) == set()


def test_no_classified_entry_is_stale():
    assert CLASSIFIED - naming(code_files(), traced_names()) == set()


def test_a_new_consumer_file_is_reported():
    files = {"apps/new_report/report.py": "spark.table('workspace.retail_demo.gold_daily_sales')",
             "apps/new_report/other.py": "gold_daily_sales_summary = 1"}
    assert unclassified(files, traced_names()) == {"apps/new_report/report.py"}
