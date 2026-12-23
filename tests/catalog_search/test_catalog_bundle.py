"""F15: the main bundle is unchanged by the feature, and the two places that define the new tables agree."""
import re
from pathlib import Path

import yaml
from sql_harness import APPLY_ACCESS_SQL

ROOT = Path(__file__).resolve().parent.parent.parent
NOTEBOOK = ROOT / "src" / "07_catalog_vector_index.py"
TABLE_PROPERTY = "delta.enableChangeDataFeed = true"


def keys(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from keys(value)
    elif isinstance(node, list):
        for value in node:
            yield from keys(value)


def test_the_bundle_has_no_catalog_task_and_no_vector_search_resource():
    text = (ROOT / "databricks.yml").read_text()
    assert "catalog_index" not in text and "07_catalog" not in text
    definition = yaml.safe_load(text)
    assert not [k for k in keys(definition) if "vector" in str(k).lower()]
    assert not [k for k in definition["resources"] if "vector" in k]


def test_the_bundle_names_no_principal_or_run_as_identity_and_no_group_outside_the_dashboard_permissions():
    # the dashboard permissions name the seven F7 groups; nothing else may name an identity
    definition = yaml.safe_load((ROOT / "databricks.yml").read_text())
    assert not set(keys(definition)) & {"run_as", "service_principal_name", "user_name"}
    resources = definition["resources"]
    assert not set(keys({name: value for name, value in resources.items() if name != "dashboards"})) & {"group_name"}


def test_the_notebook_is_not_a_task_of_any_bundle_job():
    for bundle in ROOT.glob("**/databricks.yml"):
        if ".venv" not in bundle.parts:
            assert "07_catalog_vector_index" not in bundle.read_text(), bundle


def columns(sql_text: str, table: str) -> list:
    pattern = rf"CREATE TABLE IF NOT EXISTS (?:[\w.]*\.)?{table}\s*\((.*?)\n\)\s*(TBLPROPERTIES \([^)]*\))?"
    match = re.search(pattern, sql_text, re.S)
    assert match, table
    return [line.strip().rstrip(",") for line in match.group(1).strip().splitlines()], match.group(2)


def notebook_columns(constant: str) -> tuple:
    text = NOTEBOOK.read_text()
    pattern = rf'{constant} = """\s*CREATE TABLE IF NOT EXISTS \{{table\}} \((.*?)\n\)\s*(TBLPROPERTIES \([^)]*\))?\s*"""'
    match = re.search(pattern, text, re.S)
    assert match, constant
    return [line.strip().rstrip(",") for line in match.group(1).strip().splitlines()], match.group(2)


def test_the_column_lists_of_05c_and_the_notebook_match_including_the_change_data_feed():
    sql_text = APPLY_ACCESS_SQL.read_text()
    for table, constant in (("dim_product_catalog", "CATALOG_TABLE_DDL"), ("dim_product_embedding", "EMBEDDING_TABLE_DDL")):
        assert columns(sql_text, table) == notebook_columns(constant), table
    assert notebook_columns("CATALOG_TABLE_DDL")[1] == f"TBLPROPERTIES ({TABLE_PROPERTY})"
    assert notebook_columns("EMBEDDING_TABLE_DDL")[1] is None


def test_the_columns_are_those_of_the_data_model():
    assert [c.split()[0] for c in notebook_columns("CATALOG_TABLE_DDL")[0]] == [
        "product_id", "product_name", "category", "description", "search_text"]
    assert [c.split()[0] for c in notebook_columns("EMBEDDING_TABLE_DDL")[0]] == [
        "product_id", "search_text", "embedding", "model", "built_at"]


def test_no_f15_file_uses_the_default_profile():
    files = [NOTEBOOK, ROOT / "scripts" / "f15_smoke_test.py", *(ROOT / "apps" / "catalog_search").glob("*")]
    for path in files:
        if path.is_file() and path.name != ".env":
            text = path.read_text()
            assert not re.search(r"--profile\s+DEFAULT|profile\s*=\s*['\"]DEFAULT", text), path
