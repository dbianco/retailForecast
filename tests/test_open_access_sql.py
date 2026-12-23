"""F7b: the ``open`` access mode notebooks, checked in DuckDB against the enforced ones.

DuckDB has no row filters, account groups or grants: these tests check the function bodies and what the files declare. Whether
Databricks accepts them can only be checked in a workspace (``specs/016-open-access-mode/gates.md``).
"""
import re

import pytest
from sql_harness import (
    ACCESS_SQL,
    APPLY_ACCESS_SQL,
    ROOT,
    _new_workspace,
    adapt,
    load_access_functions,
    split_notebook_statements,
)

OPEN_ACCESS_SQL = ROOT / "src" / "05_access_control_open.sql"
OPEN_APPLY_SQL = ROOT / "src" / "05c_apply_access_open.sql"
SEPARATOR = "-- COMMAND ----------"
MARKERS = ("-- SWAPPED: completeness checks", "-- SWAPPED: grant list")

FILTERED = {  # data-model.md "Grant set": read by `account users` in both modes
    "dim_store", "gold_daily_sales", "gold_crm_opportunities", "gold_store_b2b_monthly", "gold_b2b_contracts",
    "dim_crm_customer", "gold_customer_health", "gold_demand_forecast", "gold_demand_forecast_history", "forecast_accuracy",
    "gold_b2b_known_units", "gold_forecast_approved", "gold_stock_cover", "sales_metrics",
}
CHAIN_WIDE = {  # seven groups in enforced mode, `account users` in open mode
    "dim_product", "dim_promotion", "gold_promo_lift", "gold_b2b_quality", "replenishment_params", "pos_forecast_features",
    "feature_build_log", "feature_publish_log", "feature_deploy_log", "v_feature_freshness", "dim_product_catalog",
    "dim_product_embedding",
}
SELECT_GRANT = re.compile(r"GRANT SELECT ON (TABLE|VIEW|MATERIALIZED VIEW) workspace\.retail_demo\.(\w+) TO `([^`]+)`$")


@pytest.fixture(scope="module")
def con():
    db = _new_workspace()
    load_access_functions(db, groups=(), path=OPEN_ACCESS_SQL)  # a user in no group
    return db


# ---- functions ----

@pytest.mark.parametrize("region", ["Centro", "Atlantis", "", None])
def test_every_region_is_visible(con, region):
    assert con.execute("SELECT retail_can_see_region(?::VARCHAR)", [region]).fetchone()[0] is True


@pytest.mark.parametrize("regions", [["Centro"], ["AMBA", "Cuyo"], [], [None], None])
def test_every_region_list_is_visible(con, regions):
    assert con.execute("SELECT retail_can_see_any_region(?::VARCHAR[])", [regions]).fetchone()[0] is True


@pytest.mark.parametrize("email", ["a@example.com", "", None])
def test_the_email_is_not_masked(con, email):
    assert con.execute("SELECT retail_mask_email(?::VARCHAR)", [email]).fetchone()[0] == email


def test_the_open_functions_read_no_group_and_assert_nothing():
    text = OPEN_ACCESS_SQL.read_text()
    assert "is_account_group_member" not in text and "assert_true" not in text


def signatures(path):
    found = []
    for statement in split_notebook_statements(path):
        match = re.match(r"(CREATE OR REPLACE FUNCTION\s+[\w.]+\s*\([^)]*\)\s*RETURNS\s+[\w<>]+)", statement)
        assert match, f"unexpected statement: {statement}"
        found.append(" ".join(match.group(1).split()))
    return found


def test_the_open_functions_have_the_enforced_names_and_signatures():
    enforced = [s for s in split_notebook_statements(ACCESS_SQL) if s.startswith("CREATE")]
    expected = [" ".join(re.match(r"(.*?RETURNS\s+[\w<>]+)", s, flags=re.S).group(1).split()) for s in enforced]
    assert len(expected) == 3
    assert signatures(OPEN_ACCESS_SQL) == expected


# ---- apply: grants ----

def select_grants(path):
    found = []
    for statement in split_notebook_statements(path):
        if statement.startswith("GRANT SELECT"):
            match = SELECT_GRANT.match(statement)
            assert match, f"unexpected grant statement: {statement}"
            found.append(match.groups())
    return found


def test_open_grants_every_object_to_account_users_only():
    grants = select_grants(OPEN_APPLY_SQL)
    assert {principal for _, _, principal in grants} == {"account users"}
    names = [name for _, name, _ in grants]
    assert len(names) == len(set(names))
    assert set(names) == FILTERED | CHAIN_WIDE


def test_open_grants_the_same_objects_as_enforced():
    assert {g[:2] for g in select_grants(OPEN_APPLY_SQL)} == {g[:2] for g in select_grants(APPLY_ACCESS_SQL)}


def test_open_grants_nothing_on_the_schema_or_volume_and_names_no_group():
    others = [s for s in split_notebook_statements(OPEN_APPLY_SQL) if s.startswith(("GRANT", "REVOKE"))
              and not s.startswith("GRANT SELECT")]
    assert others == ["GRANT USE CATALOG ON CATALOG workspace TO `account users`",
                      "GRANT USE SCHEMA ON SCHEMA workspace.retail_demo TO `account users`"]
    assert "retail-" not in OPEN_APPLY_SQL.read_text()


def test_every_filter_is_applied_before_the_first_grant():
    statements = split_notebook_statements(OPEN_APPLY_SQL)
    first_grant = next(i for i, s in enumerate(statements) if s.startswith("GRANT"))
    assert all(i < first_grant for i, s in enumerate(statements) if "ROW FILTER" in s or "assert_true" in s)


def test_open_apply_holds_only_repeatable_statements():
    allowed = re.compile(r"^(GRANT |SELECT assert_true\(|ALTER TABLE workspace\.retail_demo\.\w+\s+SET ROW FILTER "
                         r"|CREATE TABLE IF NOT EXISTS workspace\.retail_demo\."
                         r"|CREATE OR REPLACE VIEW workspace\.retail_demo\.v_feature_freshness )")
    assert not [s for s in split_notebook_statements(OPEN_APPLY_SQL) if not allowed.match(s)]


@pytest.mark.parametrize("path", [OPEN_ACCESS_SQL, OPEN_APPLY_SQL])
def test_the_open_notebooks_delete_and_reload_nothing(path):
    statements = split_notebook_statements(path)
    assert not [s for s in statements if re.match(r"(DROP|TRUNCATE|DELETE|INSERT|UPDATE|MERGE|COPY)\b", s, flags=re.I)]
    assert not [s for s in statements if re.search(r"\b(DROP|TRUNCATE)\b|CREATE OR REPLACE TABLE", s, flags=re.I)]


# ---- apply: the part shared with the enforced file ----

def cells(path):
    return [cell.strip() for cell in path.read_text().split(SEPARATOR)]


def shared_layout(path, is_swapped):
    """The cells after the markdown header, each run of swapped cells collapsed into one placeholder."""
    layout = []
    for cell in cells(path)[1:]:
        entry = "<swapped>" if is_swapped(cell) else cell
        if not (entry == "<swapped>" and layout and layout[-1] == entry):
            layout.append(entry)
    return layout


def test_cells_outside_the_swapped_sections_are_identical():
    enforced = shared_layout(APPLY_ACCESS_SQL, lambda c: "assert_true" in c or "GRANT SELECT" in c)
    opened = shared_layout(OPEN_APPLY_SQL, lambda c: any(marker in c for marker in MARKERS))
    for ours, theirs in zip(opened, enforced):
        assert ours == theirs, f"cells differ, starting with: {theirs.splitlines()[0]!r} / {ours.splitlines()[0]!r}"
    assert len(opened) == len(enforced), f"one file has an extra cell: {max(opened, enforced, key=len)[-1].splitlines()[0]!r}"


def test_statements_other_than_select_grants_and_checks_are_identical():
    def others(path):
        return [s for s in split_notebook_statements(path) if not s.startswith(("GRANT SELECT", "SELECT assert_true"))]

    assert others(OPEN_APPLY_SQL) == others(APPLY_ACCESS_SQL)


# ---- apply: completeness checks ----

def assertions(path):
    return [s for s in split_notebook_statements(path) if s.startswith("SELECT assert_true")]


def without_message(statement):
    return re.sub(r",\s*'[^']*'\s*\)$", ")", statement)


def test_open_keeps_exactly_the_checks_that_do_not_depend_on_groups():
    enforced = assertions(APPLY_ACCESS_SQL)
    kept = [s for s in enforced if "count(DISTINCT store_id)" not in s and "region IS NULL" not in s]
    opened = assertions(OPEN_APPLY_SQL)
    assert (len(enforced), len(kept), len(opened)) == (5, 3, 3)
    assert without_message(opened[0]) == without_message(kept[0])  # the revenue check, its message names no group
    assert opened[1:] == kept[1:]  # the two F15 checks
    assert not [s for s in opened if "retail-hq" in s]


def revenue_db(monthly):
    db = _new_workspace()
    load_access_functions(db)
    db.execute("CREATE TABLE gold_daily_sales AS SELECT * FROM (VALUES ('S01', 250.0), ('S04', 100.0)) "
               "AS t(store_id, net_revenue)")
    db.execute(f"CREATE TABLE gold_store_b2b_monthly AS SELECT * FROM (VALUES {monthly}) AS t(store_id, retail_revenue)")
    return db


def test_the_revenue_check_passes_on_complete_tables():
    revenue_db("('S01', 250.0), ('S04', 100.0)").execute(adapt(assertions(OPEN_APPLY_SQL)[0])).fetchall()


def test_the_revenue_check_fails_on_partial_tables():
    with pytest.raises(Exception, match="revenue differs"):
        revenue_db("('S04', 100.0)").execute(adapt(assertions(OPEN_APPLY_SQL)[0])).fetchall()


def catalog_db(catalog, embedded):
    db = _new_workspace()
    load_access_functions(db)
    db.execute("CREATE TABLE dim_product AS SELECT * FROM (VALUES ('P1'), ('P2')) AS t(product_id)")
    for table, ids in (("dim_product_catalog", catalog), ("dim_product_embedding", embedded)):
        db.execute(f"CREATE TABLE {table} (product_id VARCHAR)")
        for product_id in ids:
            db.execute(f"INSERT INTO {table} VALUES ('{product_id}')")
    return db


def run_catalog_checks(db):
    for check in assertions(OPEN_APPLY_SQL)[1:]:
        db.execute(adapt(check)).fetchall()


@pytest.mark.parametrize("catalog, embedded", [((), ()), (("P1", "P2"), ("P1",))])
def test_the_catalog_checks_pass_when_empty_or_complete(catalog, embedded):
    run_catalog_checks(catalog_db(catalog, embedded))


@pytest.mark.parametrize("catalog, embedded, message", [
    (("P1",), (), "does not cover"), (("P1", "P2"), ("P1", "P9"), "not in dim_product_catalog"),
])
def test_the_catalog_checks_fail_on_partial_builds(catalog, embedded, message):
    with pytest.raises(Exception, match=message):
        run_catalog_checks(catalog_db(catalog, embedded))
