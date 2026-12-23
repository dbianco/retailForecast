"""Region-based access (F7): functions, filter and mask declarations, grants and job order, checked in DuckDB.

DuckDB has no row filters, column masks, account groups or grants. These tests check the logic of the functions and what the
files declare; whether Databricks enforces it can only be checked in a workspace with non-admin users.
"""
import re
import shutil
from pathlib import Path

import pytest
import yaml
from sql_harness import (
    ACCESS_SQL,
    APPLY_ACCESS_SQL,
    CRM_AI_SETUP_SQL,
    FIXTURES,
    PIPELINE_SQL,
    RETAIL_PIPELINE_SQL,
    STOCK_COVER_SQL,
    _new_workspace,
    access_rules,
    adapt,
    build_database,
    build_stock_cover_db,
    filtered_rows,
    load_access_functions,
    set_groups,
    split_notebook_statements,
    split_statements,
)

from forecast_lib import FEATURES

ROOT = Path(__file__).resolve().parent.parent
CRM_AI_GRANTS_SQL = ROOT / "src" / "09c_crm_ai_grants.sql"
CONTRACT = ROOT / "specs" / "008-region-row-filters" / "contracts" / "access-matrix.md"
METRIC_VIEW_SQL = ROOT / "src" / "02_metric_view.sql"
HQ = "retail-hq"
REGIONS = ["AMBA", "Centro", "Cuyo", "NOA", "Patagonia", "Costa"]
GROUPS = [HQ] + [f"retail-region-{r.lower()}" for r in REGIONS]
CENTRO, AMBA = "retail-region-centro", "retail-region-amba"

PIPELINE_TABLES = [
    "dim_store", "gold_daily_sales", "gold_crm_opportunities", "gold_store_b2b_monthly", "gold_b2b_contracts", "dim_crm_customer",
    "gold_customer_health",
]
# One row per company with a list of regions: visible to a user of any of them
ANY_REGION_TABLES = ["dim_crm_customer", "gold_customer_health"]
NOTEBOOK_TABLES = [
    "gold_demand_forecast", "gold_demand_forecast_history", "forecast_accuracy", "gold_b2b_known_units", "gold_forecast_approved",
    "pos_forecast_features", "gold_opportunity_sentiment_cache", "gold_weekly_at_risk_digest_cache",
]
# Chain-wide logs of F14: created by 05c so that they can be granted before the first publish or deploy
F14_LOGS = ["feature_build_log", "feature_publish_log", "feature_deploy_log"]
GROUP_RESTRICTIONS = ("chain-wide", "region filter, seven groups only")
NOT_GRANTED = "region filter, not granted"
FILTERED_TABLES = PIPELINE_TABLES + NOTEBOOK_TABLES


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    root = tmp_path_factory.mktemp("access") / "fx"
    shutil.copytree(FIXTURES, root)
    shutil.copytree(FIXTURES / "access", root, dirs_exist_ok=True)
    db = build_database(root)
    for table in NOTEBOOK_TABLES:  # written by the forecast notebook, so the pipeline harness does not build them
        db.execute(f"CREATE TABLE {table} AS SELECT * FROM (VALUES ('S04', 'Centro'), ('S01', 'AMBA'), ('S99', NULL)) "
                   "AS t(store_id, region)")
    return db


def as_user(db, *groups):
    set_groups(db, groups)
    return db


def unfiltered(db, table):
    return db.execute(f"SELECT * FROM {table}").df()


def regions_of(frame):
    if "regions" in frame:
        return {r for values in frame["regions"] for r in values}
    return set(frame["region"].dropna())


# ---- T009: functions ----

@pytest.mark.parametrize("groups, region, visible", [
    ([HQ], "Centro", True), ([HQ], None, True), ([HQ], "Atlantis", True),
    ([CENTRO], "Centro", True), ([CENTRO], "AMBA", False), ([CENTRO], None, False), ([CENTRO], "Atlantis", False),
    ([CENTRO, AMBA], "Centro", True), ([CENTRO, AMBA], "AMBA", True), ([CENTRO, AMBA], "Cuyo", False),
    ([], "Centro", False), ([], None, False),
])
def test_can_see_region(con, groups, region, visible):
    assert as_user(con, *groups).execute("SELECT retail_can_see_region(?)", [region]).fetchone()[0] is visible


@pytest.mark.parametrize("groups, regions, visible", [
    ([HQ], [], True), ([HQ], None, True), ([HQ], ["Centro"], True),
    ([CENTRO], ["AMBA", "Centro"], True), ([CENTRO], ["AMBA"], False), ([CENTRO], [], False), ([CENTRO], None, False),
    ([CENTRO, AMBA], ["AMBA"], True), ([], ["Centro"], False), ([], [], False),
])
def test_can_see_any_region(con, groups, regions, visible):
    got = as_user(con, *groups).execute("SELECT retail_can_see_any_region(?::VARCHAR[])", [regions]).fetchone()[0]
    assert got is visible


@pytest.mark.parametrize("groups, email, shown", [
    ([HQ], "a@example.com", "a@example.com"), ([CENTRO], "a@example.com", "***"), ([], "a@example.com", "***"),
    ([HQ], None, None), ([CENTRO], None, None),
])
def test_mask_email(con, groups, email, shown):
    assert as_user(con, *groups).execute("SELECT retail_mask_email(?::VARCHAR)", [email]).fetchone()[0] == shown


def test_the_guard_is_the_first_statement_of_the_functions_file():
    first = split_notebook_statements(ACCESS_SQL)[0]
    assert first == "SELECT assert_true(is_account_group_member('retail-hq'), 'Pipeline owner must be in retail-hq')"


# ---- T012: a regional user sees only their region ----

def test_every_filtered_table_declares_the_expected_filter():
    filters, masks = access_rules()
    expected = {t: ("retail_can_see_region", "region") for t in FILTERED_TABLES}
    expected.update({t: ("retail_can_see_any_region", "regions") for t in ANY_REGION_TABLES})
    assert filters == expected
    assert masks == {"dim_crm_customer": {"email": "retail_mask_email"}}


@pytest.mark.parametrize("table", FILTERED_TABLES)
def test_centro_user_sees_only_centro(con, table):
    frame = filtered_rows(as_user(con, CENTRO), table)
    assert len(frame) > 0
    if table in ANY_REGION_TABLES:  # a customer of two regions is shown, with both listed
        assert all("Centro" in values for values in frame["regions"])
    else:
        assert regions_of(frame) == {"Centro"} and frame["region"].notna().all()


@pytest.mark.parametrize("table", FILTERED_TABLES)
def test_two_groups_see_the_union(con, table):
    def rows(*groups):
        return set(filtered_rows(as_user(con, *groups), table).drop(columns=["email"], errors="ignore").astype(str)
                   .itertuples(index=False, name=None))

    assert rows(CENTRO, AMBA) == rows(CENTRO) | rows(AMBA)
    assert rows(CENTRO) and rows(AMBA)


def test_customer_regions_and_who_sees_each_customer(con):
    regions = {r[0]: list(r[1]) for r in con.execute("SELECT customer_id, regions FROM dim_crm_customer").fetchall()}
    assert regions == {10: ["AMBA", "Centro"], 12: ["Centro"], 13: [], 14: ["AMBA"], 15: []}

    def seen(*groups):
        return set(filtered_rows(as_user(con, *groups), "dim_crm_customer")["customer_id"])

    assert seen(CENTRO) == {10, 12}
    assert seen(AMBA) == {10, 14}
    assert seen(HQ) == {10, 12, 13, 14, 15}


def test_opportunity_without_a_store_is_shown_to_hq_only(con):
    def seen(group):
        return set(filtered_rows(as_user(con, group), "gold_crm_opportunities")["opportunity_id"])

    assert 102 in seen(HQ)
    assert 102 not in seen(CENTRO) | seen(AMBA)


def test_contracts_carry_the_region_of_their_store(con):
    rows = dict(con.execute("SELECT opportunity_id, region FROM gold_b2b_contracts").fetchall())
    assert rows[1] == "Centro" and rows[101] == "AMBA" and rows[102] is None


def test_metric_view_reads_a_filtered_table():
    # The metric view has no filter of its own: it inherits the one of its source (platform behaviour, gate G6)
    source = re.search(r"^source:\s*(\S+)", METRIC_VIEW_SQL.read_text(), flags=re.M).group(1)
    assert source == "workspace.retail_demo.gold_daily_sales"
    assert "gold_daily_sales" in access_rules()[0]


def test_stock_cover_is_limited_to_the_askers_regions():
    fixtures = ROOT / "tests" / "fixtures"
    db = build_stock_cover_db(fixtures / "silver_inventory_f6.csv", fixtures / "gold_demand_forecast_f6.csv")

    def stores(*groups):
        return {r[0] for r in as_user(db, *groups).execute("SELECT store_id FROM gold_stock_cover").fetchall()}

    assert stores(HQ) == {"S01", "S02", "S03", "S04"}
    assert stores(CENTRO) == {"S04"}
    assert stores(AMBA) == {"S01", "S02", "S03"}
    assert stores("retail-region-cuyo") == set()
    assert stores() == set()


# ---- T021: HQ sees everything, everyone else nothing ----

@pytest.mark.parametrize("table", FILTERED_TABLES)
def test_hq_sees_the_same_rows_as_without_filters(con, table):
    assert len(filtered_rows(as_user(con, HQ), table)) == len(unfiltered(con, table))


@pytest.mark.parametrize("table", FILTERED_TABLES)
def test_a_user_in_no_group_sees_no_rows(con, table):
    assert len(filtered_rows(as_user(con), table)) == 0
    assert len(filtered_rows(as_user(con, "some-other-group"), table)) == 0


@pytest.mark.parametrize("table", [t for t in FILTERED_TABLES if t not in ANY_REGION_TABLES])
def test_regional_results_and_rows_without_region_add_up_to_hq(con, table):
    regional = sum(len(filtered_rows(as_user(con, f"retail-region-{r.lower()}"), table)) for r in REGIONS)
    without_region = int(unfiltered(con, table)["region"].isna().sum())
    assert regional + without_region == len(filtered_rows(as_user(con, HQ), table))


def contract_rows():
    """(object, restriction, applied in) rows of the access contract; one tuple per object."""
    rows = []
    for line in CONTRACT.read_text().splitlines():
        cells = [c.strip() for c in line.split("|")[1:-1]]
        if len(cells) == 4 and cells[0].startswith("`"):
            rows += [(name, cells[2], cells[3]) for name in re.findall(r"`(\w+)`", cells[0])]
    return rows


GRANT = re.compile(r"GRANT (USE CATALOG|USE SCHEMA|SELECT) ON (CATALOG|SCHEMA|TABLE|VIEW|MATERIALIZED VIEW) ([\w.]+) "
                   r"TO `([^`]+)`$")


def grants():
    found = []
    for statement in split_notebook_statements(APPLY_ACCESS_SQL) + split_notebook_statements(CRM_AI_GRANTS_SQL):
        if statement.upper().startswith(("GRANT", "REVOKE")):
            match = GRANT.match(statement)
            assert match, f"unexpected grant statement: {statement}"
            found.append(match.groups())
    return found


def test_select_is_granted_on_exactly_the_contract_objects_to_the_right_principals():
    expected = set()
    for name, restriction, _ in contract_rows():
        if restriction.startswith(NOT_GRANTED):
            continue
        principals = GROUPS if restriction.startswith(GROUP_RESTRICTIONS) else ["account users"]
        expected |= {(f"workspace.retail_demo.{name}", principal) for principal in principals}
    selects = [(obj, principal) for privilege, _, obj, principal in grants() if privilege == "SELECT"]
    assert len(selects) == len(set(selects)) == len(expected)
    assert set(selects) == expected


def test_no_grant_on_the_schema_volume_or_unrestricted_tables():
    all_grants = grants()
    assert [g for g in all_grants if g[0] != "SELECT"] == [
        ("USE CATALOG", "CATALOG", "workspace", "account users"),
        ("USE SCHEMA", "SCHEMA", "workspace.retail_demo", "account users"),
    ]
    assert not [g for g in all_grants if g[0] == "SELECT" and g[1] in ("CATALOG", "SCHEMA")]
    hidden = ("bronze_", "silver_", "crm_latest_snapshot", "dim_crm_tag", "dim_crm_industry", "gold_crm_deleted_records", "raw")
    assert not [g for g in all_grants if g[2].split(".")[-1].startswith(hidden)]


def test_filters_are_applied_before_the_first_grant():
    statements = split_notebook_statements(APPLY_ACCESS_SQL)
    first_grant = next(i for i, s in enumerate(statements) if s.startswith("GRANT"))
    assert all(i < first_grant for i, s in enumerate(statements) if "ROW FILTER" in s or "assert_true" in s)


def test_the_f16_files_hold_only_repeatable_statements():
    allowed = re.compile(r"^(CREATE TABLE IF NOT EXISTS workspace\.retail_demo\.\w+ "
                         r"|CREATE OR REPLACE VIEW workspace\.retail_demo\.\w+ "
                         r"|ALTER TABLE workspace\.retail_demo\.\w+\s+SET ROW FILTER )")
    assert not [s for s in split_notebook_statements(CRM_AI_SETUP_SQL) if not allowed.match(s)]
    assert all(s.startswith("GRANT SELECT ON ") for s in split_notebook_statements(CRM_AI_GRANTS_SQL))


# ---- T023: completeness checks that stop a partial refresh from being granted ----

def completeness_db(monthly="('S01', 250.0), ('S04', 100.0)", opportunity_region="'AMBA'"):
    db = _new_workspace()
    load_access_functions(db)
    db.execute("CREATE TABLE silver_sales AS SELECT * FROM (VALUES ('S01'), ('S04')) AS t(store_id)")
    db.execute("CREATE TABLE gold_daily_sales AS SELECT * FROM (VALUES ('S01', 250.0, 'AMBA'), ('S04', 100.0, 'Centro')) "
               "AS t(store_id, net_revenue, region)")
    db.execute(f"CREATE TABLE gold_store_b2b_monthly AS SELECT * FROM (VALUES {monthly}) AS t(store_id, retail_revenue)")
    db.execute(f"CREATE TABLE gold_crm_opportunities AS SELECT * FROM (VALUES ('S01', {opportunity_region}), (NULL, NULL)) "
               "AS t(store_id, region)")
    return db


def completeness_checks(f15):
    checks = [s for s in split_notebook_statements(APPLY_ACCESS_SQL) if "assert_true" in s
              and ("dim_product_catalog" in s or "dim_product_embedding" in s) == f15]
    assert len(checks) == (2 if f15 else 3)
    return checks


def run_checks(db):
    for check in completeness_checks(f15=False):
        db.execute(adapt(check)).fetchall()


def catalog_db(catalog=("P1", "P2"), embedded=("P1", "P2")):
    db = _new_workspace()
    load_access_functions(db)
    db.execute("CREATE TABLE dim_product AS SELECT * FROM (VALUES ('P1'), ('P2')) AS t(product_id)")
    for table, ids in (("dim_product_catalog", catalog), ("dim_product_embedding", embedded)):
        db.execute(f"CREATE TABLE {table} (product_id VARCHAR)")
        for product_id in ids:
            db.execute(f"INSERT INTO {table} VALUES ('{product_id}')")
    return db


def run_f15_checks(db):
    for check in completeness_checks(f15=True):
        db.execute(adapt(check)).fetchall()


@pytest.mark.parametrize("catalog, embedded", [
    ((), ()), (("P1", "P2"), ()), (("P1", "P2"), ("P1",)), (("P1", "P2"), ("P1", "P2")),
])
def test_catalog_checks_pass_when_empty_or_complete(catalog, embedded):
    run_f15_checks(catalog_db(catalog, embedded))


@pytest.mark.parametrize("catalog, embedded, message", [
    (("P1",), (), "does not cover"),
    (("P1", "P9"), (), "does not cover"),  # same count as dim_product, one product swapped for an unrelated one
    (("P1", "P1"), (), "does not cover"),  # same count, duplicated id
    (("P1", "P2"), ("P1", "P9"), "not in dim_product_catalog"),
])
def test_catalog_checks_fail_on_partial_builds(catalog, embedded, message):
    with pytest.raises(Exception, match=message):
        run_f15_checks(catalog_db(catalog, embedded))


def test_completeness_checks_pass_on_complete_tables():
    run_checks(completeness_db())


@pytest.mark.parametrize("broken, message", [
    (dict(monthly="('S04', 100.0)"), "stores"),
    (dict(monthly="('S01', 90.0), ('S04', 100.0)"), "revenue"),
    (dict(opportunity_region="NULL"), "region"),
])
def test_completeness_checks_fail_on_partial_tables(broken, message):
    with pytest.raises(Exception, match=message):
        run_checks(completeness_db(**broken))


# ---- T026: customer email ----

def test_customer_email_comes_from_the_latest_partner_version_and_is_masked(con):
    def emails(group):
        frame = filtered_rows(as_user(con, group), "dim_crm_customer")
        return dict(zip(frame["customer_id"], frame["email"]))

    hq = emails(HQ)
    assert hq[10] == "new.address@example.com" and hq[14] == "palermo@example.com"
    assert hq[12] != "***" and not isinstance(hq[12], str)
    assert emails(CENTRO)[10] == "***" and not isinstance(emails(CENTRO)[12], str)  # NULL stays NULL


# ---- T030: versioned, repeatable, applied by the job ----

def bundle():
    return yaml.safe_load((ROOT / "databricks.yml").read_text())


def test_job_order():
    tasks = {t["task_key"]: t for t in bundle()["resources"]["jobs"]["retail_daily"]["tasks"]}
    needs = {key: {d["task_key"] for d in t.get("depends_on", [])} for key, t in tasks.items()}
    assert needs == {
        "setup_schema": set(),
        "access_mode_check": {"setup_schema"},
        "access_is_open": {"access_mode_check"},
        "access_functions": {"access_is_open"},
        "access_functions_open": {"access_is_open"},
        "seed_data": {"access_functions", "access_functions_open"},
        "seed_odoo": {"access_functions", "access_functions_open"},
        "refresh_pipeline": {"seed_data", "seed_odoo"},
        "demand_forecast": {"refresh_pipeline"},
        "stock_cover": {"demand_forecast"},
        "metric_view": {"refresh_pipeline"},
        "access_is_open_apply": {"stock_cover", "metric_view"},
        "apply_access": {"access_is_open_apply"},
        "apply_access_open": {"access_is_open_apply"},
        "build_feature_table": {"apply_access", "apply_access_open"},
        "refresh_serving": {"build_feature_table"},
        "crm_ai_setup": {"apply_access", "apply_access_open"},
        "access_is_open_crm_ai": {"crm_ai_setup"},
        "crm_ai_grants": {"access_is_open_crm_ai"},
        "crm_ai_grants_open": {"access_is_open_crm_ai"},
        "crm_ai": {"crm_ai_setup"},
    }
    paths = {key: t["notebook_task"]["notebook_path"] for key, t in tasks.items() if "notebook_task" in t}
    assert paths["access_functions"] == "./src/05_access_control.sql"
    assert paths["metric_view"] == "./src/02_metric_view.sql"
    assert paths["apply_access"] == "./src/05c_apply_access.sql"
    assert paths["access_mode_check"] == "./src/05_access_mode_check.sql"
    assert paths["access_functions_open"] == "./src/05_access_control_open.sql"
    assert paths["apply_access_open"] == "./src/05c_apply_access_open.sql"
    assert paths["build_feature_table"] == "./src/08_build_feature_table.py"
    assert paths["refresh_serving"] == "./src/08c_trigger_serving_refresh.py"
    assert tasks["refresh_serving"]["timeout_seconds"] == 3600


def test_the_main_bundle_names_no_service_principal_and_no_lakebase_object():
    """F14: a default deploy on a fresh workspace must not depend on an identity or a project that may not exist."""
    def keys(node):
        if isinstance(node, dict):
            for key, value in node.items():
                yield key
                yield from keys(value)
        elif isinstance(node, list):
            for value in node:
                yield from keys(value)

    definition = bundle()
    assert not set(keys(definition)) & {"run_as", "service_principal_name", "database_instances", "postgres_projects",
                                        "database_catalogs", "synced_database_tables"}
    assert not [name for name in definition["variables"] if "principal" in name or "lakebase" in name]


def test_dashboard_runs_as_the_viewer_and_is_readable_by_the_seven_groups():
    definition = bundle()
    dashboard = definition["resources"]["dashboards"]["retail_dashboard"]
    assert dashboard["embed_credentials"] is False
    assert dashboard["permissions"] == "${var.dashboard_readers}"
    readers = definition["variables"]["dashboard_readers"]["default"]
    assert sorted((p["group_name"], p["level"]) for p in readers) == sorted((g, "CAN_READ") for g in GROUPS)


def test_functions_can_be_recreated():
    creates = [s for s in split_notebook_statements(ACCESS_SQL) if s.startswith("CREATE")]
    assert len(creates) == 3 and all(s.startswith("CREATE OR REPLACE FUNCTION workspace.retail_demo.") for s in creates)


def test_apply_access_holds_only_repeatable_statements():
    allowed = re.compile(r"^(GRANT |SELECT assert_true\(|ALTER TABLE workspace\.retail_demo\.\w+\s+SET ROW FILTER "
                         r"|CREATE TABLE IF NOT EXISTS workspace\.retail_demo\."
                         r"(gold_forecast_approved|pos_forecast_features|feature_build_log|feature_publish_log"
                         r"|feature_deploy_log|dim_product_catalog|dim_product_embedding) "
                         r"|CREATE OR REPLACE VIEW workspace\.retail_demo\.v_feature_freshness )")
    assert not [s for s in split_notebook_statements(APPLY_ACCESS_SQL) if not allowed.match(s)]


def test_each_filtered_object_declares_its_filter_where_the_contract_says():
    def declares(path, name):
        statements = split_notebook_statements(path)
        schema = r"workspace\.retail_demo\."
        pattern = (rf"MATERIALIZED VIEW {name}\b.*WITH ROW FILTER|ALTER TABLE {schema}{name}\s+SET ROW FILTER"
                   rf"|VIEW {schema}{name}\b.*retail_can_see_region")
        return any(re.search(pattern, s, flags=re.S) for s in statements)

    files = {"pipeline SQL": [RETAIL_PIPELINE_SQL, PIPELINE_SQL], "`05c_apply_access.sql`": [APPLY_ACCESS_SQL],
             "`05_stock_cover.sql`": [STOCK_COVER_SQL], "`09_crm_ai_setup.sql`": [CRM_AI_SETUP_SQL]}
    checked = 0
    for name, _, applied_in in contract_rows():
        if applied_in in files:
            assert any(declares(path, name) for path in files[applied_in]), f"{name}: no filter in {applied_in}"
            checked += 1
    assert checked == 18


# ---- F14: forecast features ----

FEATURE_TYPES = {
    **{c: "STRING" for c in ("store_id", "product_id", "feature_date", "category", "region", "store_format", "build_id")},
    **{c: "DOUBLE" for c in ("lag_28", "lag_35", "lag_42", "lag_49", "lag_364", "mean_28_lag28", "mean_7_lag28",
                             "discount_pct")},
    **{c: "BIGINT" for c in ("dow", "month", "day_of_year", "is_holiday", "is_xmas_peak")},
    "last_sales_date": "DATE",
}
NOT_NULL = {"store_id", "product_id", "feature_date"}


def created_columns(table):
    statement = next(s for s in split_notebook_statements(APPLY_ACCESS_SQL)
                     if s.startswith(f"CREATE TABLE IF NOT EXISTS workspace.retail_demo.{table} "))
    body = statement[statement.index("(") + 1:statement.rindex(")")]
    columns = [line.strip().rstrip(",") for line in body.splitlines() if line.strip()]
    return {c.split()[0]: c.split(None, 1)[1] for c in columns if not c.startswith("CONSTRAINT")}


def test_feature_table_columns_are_the_model_features_and_the_build_columns():
    columns = created_columns("pos_forecast_features")
    assert set(columns) == set(FEATURES) | {"feature_date", "last_sales_date", "build_id"}
    assert {name: kind.split()[0] for name, kind in columns.items()} == FEATURE_TYPES
    assert {name for name, kind in columns.items() if kind.endswith("NOT NULL")} == NOT_NULL


def test_feature_table_has_the_primary_key_the_publish_needs():
    text = APPLY_ACCESS_SQL.read_text()
    assert re.search(r"PRIMARY KEY \(store_id, product_id, feature_date\)", text)
    assert "TIMESERIES" not in text


@pytest.mark.parametrize("table, expected", [
    ("feature_build_log", ["build_id", "last_sales_date", "row_count", "built_at"]),
    ("feature_publish_log", ["build_id", "last_sales_date", "first_feature_date", "last_feature_date", "row_count",
                             "published_at"]),
    ("feature_deploy_log", ["build_id", "action", "model_version", "point_version", "p10_version", "p90_version",
                            "first_date", "last_date", "code_hash", "deployed_at"]),
])
def test_feature_log_columns(table, expected):
    assert list(created_columns(table)) == expected


def test_v_sales_comparison_all_has_no_grants():
    """F13: the unfiltered comparison holds per-store rows, so no file may grant it (only its owner reads it)."""
    files = sorted((ACCESS_SQL.parent).rglob("*.sql"))
    assert any("v_sales_comparison_all" in path.read_text() for path in files)

    granting = [(path.name, statement) for path in files for statement in split_statements(path.read_text())
                if re.search(r"\bGRANT\b", statement, flags=re.I) and "v_sales_comparison_all" in statement.lower()]

    assert not granting
