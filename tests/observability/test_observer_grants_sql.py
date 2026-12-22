"""``01d_stream_observer_grants.sql`` (F13, FR-016): guarded, parameterised, and only the four grants the observer needs.

The file has not run in a workspace; this checks its text.
"""
from __future__ import annotations

import re
from pathlib import Path

from sql_harness import split_statements

PATH = Path(__file__).resolve().parents[2] / "src" / "01d_stream_observer_grants.sql"
BUNDLE = PATH.parents[1] / "stream" / "databricks.yml"


def test_01d_grants_one_execute_immediate_per_statement_and_uses_parameters():
    text = PATH.read_text()
    statements = [s for s in split_statements(text) if s]
    grants = [s for s in statements if s.startswith("EXECUTE IMMEDIATE")]

    assert len(grants) == 4                                                                            # (a)
    for grant in grants:                                                                               # (b)
        literals = "".join(re.findall(r"'([^']*)'", grant))
        variables = set(re.findall(r"\b(cat|sch|sp)\b", re.sub(r"'[^']*'", "", grant)))
        assert "sp" in variables and "cat" in variables
        assert "sch" in variables or "ON CATALOG" in literals
        assert "workspace" not in literals and "retail_demo" not in literals
        assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}", grant)
    for marker in (":catalog", ":schema", ":observer_principal_id"):                                   # (c)
        assert marker in text
    assert "${" not in text
    assert not [s for s in statements if re.match(r"(GRANT|REVOKE)\b", s)]                             # (d)
    assert statements[0].startswith("SELECT assert_true(:observer_principal_id != ''")                 # (e)


def test_01d_grants_only_the_catalog_the_schema_and_the_two_views():
    grants = [s for s in split_statements(PATH.read_text()) if s.startswith("EXECUTE IMMEDIATE")]
    literals = [re.sub(r"\s+", " ", "|".join(re.findall(r"'([^']*)'", grant))) for grant in grants]

    assert [literal.split("`")[0] for literal in literals] == [
        "GRANT USE CATALOG ON CATALOG ", "GRANT USE SCHEMA ON SCHEMA ", "GRANT SELECT ON ", "GRANT SELECT ON "]
    assert [name for literal in literals for name in re.findall(r"\bv_\w+", literal)] == [
        "v_stream_reconciliation_health", "v_sales_stream_status"]


def test_the_grant_job_passes_the_three_parameters_and_the_principal_has_no_default_value():
    bundle = __import__("yaml").safe_load(BUNDLE.read_text())

    assert bundle["variables"]["observer_principal_id"]["default"] == ""
    task = bundle["resources"]["jobs"]["grant_observer"]["tasks"][0]["notebook_task"]
    assert task["notebook_path"] == "../src/01d_stream_observer_grants.sql"
    assert task["base_parameters"] == {
        "catalog": "${var.catalog}", "schema": "${var.schema}", "observer_principal_id": "${var.observer_principal_id}"}
