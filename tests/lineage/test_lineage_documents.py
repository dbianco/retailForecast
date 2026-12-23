"""F17: the documents of the lineage walkthrough (smoke test query, permission text, contract document, README, recipe)."""
from __future__ import annotations

import re
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[2]
GUIDE = ROOT / "docs" / "lineage" / "README.md"
NOTEBOOK = ROOT / "src" / "10_lineage_walkthrough.sql"
CONTRACT = ROOT / "contracts" / "events" / "retail.sales.line.v1.md"
README = ROOT / "README.md"

# Research R1: the only columns of system.access.table_lineage the feature reads.
LINEAGE_COLUMNS = (
    "source_table_full_name VARCHAR, target_table_full_name VARCHAR, source_path VARCHAR, source_type VARCHAR, "
    "target_type VARCHAR, entity_type VARCHAR, entity_id VARCHAR, event_time TIMESTAMP"
)
DAILY = "workspace.retail_demo.gold_daily_sales"


def _smoke_query() -> str:
    blocks = re.findall(r"```sql\n(.*?)```", GUIDE.read_text(), flags=re.S)
    queries = [b for b in blocks if b.lstrip().startswith("SELECT")]
    assert len(queries) == 1, "the guide carries exactly one smoke test query"
    return queries[0]


def test_smoke_query_returns_both_directions_and_readers():
    con = duckdb.connect(":memory:")
    con.execute(f"CREATE TABLE lineage ({LINEAGE_COLUMNS})")
    silver, stock = "workspace.retail_demo.silver_sales", "workspace.retail_demo.gold_store_b2b_monthly"
    rows = [
        (silver, DAILY, None, "STREAMING_TABLE", "MATERIALIZED_VIEW", "PIPELINE", "p1", "2026-12-01 10:00:00"),
        (DAILY, stock, None, "MATERIALIZED_VIEW", "MATERIALIZED_VIEW", "PIPELINE", "p1", "2026-12-01 11:00:00"),
        (DAILY, DAILY, None, "MATERIALIZED_VIEW", "MATERIALIZED_VIEW", "PIPELINE", "p1", "2026-12-02 00:00:00"),
        (DAILY, None, None, "MATERIALIZED_VIEW", None, "DASHBOARD_V3", "d1", "2026-12-01 12:00:00"),
    ]
    con.executemany("INSERT INTO lineage VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)

    result = con.execute(_smoke_query().replace("system.access.table_lineage", "lineage")).fetchall()

    found = {(direction, other, entity) for direction, other, _, _, entity, _, _ in result}
    assert found == {
        ("upstream", silver, "PIPELINE"),
        ("downstream", stock, "PIPELINE"),
        ("downstream", None, "DASHBOARD_V3"),
    }


@pytest.mark.parametrize("statement", [
    "GRANT USE CATALOG ON CATALOG system TO",
    "GRANT USE SCHEMA ON SCHEMA system.access TO",
    "GRANT SELECT ON TABLE system.access.table_lineage TO",
])
def test_guide_states_the_permission(statement):
    assert statement in GUIDE.read_text()


def test_no_file_uses_the_default_profile():
    pattern = re.compile(r"(--profile|-p|DATABRICKS_CONFIG_PROFILE)[ =]+[\"']?DEFAULT\b")
    for path in (GUIDE, NOTEBOOK, CONTRACT):
        if path.exists():
            assert not pattern.search(path.read_text()), path


def _section(text: str, heading: str) -> str:
    """The body of ``heading`` (with its ``#`` marks), up to the next heading of the same or a higher level."""
    level = len(heading.split()[0])
    match = re.search(rf"^{re.escape(heading)}\n(.*?)(?=^#{{1,{level}}} |\Z)", text, flags=re.M | re.S)
    assert match, heading
    return match.group(1)


def _broken_links(path: Path, text: str) -> list[str]:
    targets = re.findall(r"\]\(([^)\s]+)\)", text)
    return [t for t in targets if not t.startswith(("http", "#")) and not (path.parent / t.split("#")[0]).exists()]


# --- Contract document and README (FR-011, FR-012) ---

@pytest.mark.parametrize("name", [
    "retail.sales.line.v1",
    "workspace.retail_demo.bronze_sales_stream",
    "src/pipeline/retail_stream_pipeline.py",
    "src/stream_lag_lib.py",
    "observability/local/exporters/lag_exporter.py",
    "retail.sales.line.v1.avsc",
    "retail.sales.line.v1.schema.json",
    "v_sales_comparison_all",
    "v_sales_stream_status",
    "v_sales_batch_vs_stream",
    "v_stream_reconciliation_health",
    "maintained by hand",
])
def test_contract_document_names(name):
    assert name in CONTRACT.read_text()


def test_readme_has_the_lineage_section():
    section = _section(README.read_text(), "## Reading lineage")
    assert "### What lineage covers and doesn't" in section
    assert "(contracts/events/retail.sales.line.v1.md)" in section
    assert "not guaranteed" in section


def test_links_resolve():
    assert _broken_links(README, _section(README.read_text(), "## Reading lineage")) == []
    for path in (GUIDE, CONTRACT):
        assert _broken_links(path, path.read_text()) == [], path


# --- Catalog Explorer recipe (FR-010) ---

def _recipe() -> str:
    return _section(GUIDE.read_text(), "## Recipe: the same three questions in Catalog Explorer")


def test_recipe_has_one_numbered_section_per_question():
    assert re.findall(r"^### (\d)\. \((\w)\) ", _recipe(), flags=re.M) == [("1", "a"), ("2", "b"), ("3", "c")]


def test_recipe_links_the_contract_and_explains_hidden_objects():
    recipe = _recipe()
    assert "(../../contracts/events/retail.sales.line.v1.md)" in recipe
    assert "masked" in recipe


def test_recipe_marks_each_missing_screenshot_in_words():
    text = GUIDE.read_text()
    for image in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text):
        assert (GUIDE.parent / image).exists(), image
    pending = [line for line in text.splitlines() if "Screenshot pending" in line]
    for line in pending:
        assert re.fullmatch(r"Screenshot pending: .+ \(NOT RUN, gates\.md\)", line), line
    images = list(GUIDE.parent.glob("*.png"))
    assert pending or images
