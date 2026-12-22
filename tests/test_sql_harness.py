"""Spike: the harness must load the CURRENT crm_pipeline.sql unchanged and give sensible rows."""
import duckdb
from sql_harness import FIXTURES, PIPELINE_SQL, adapt, build_database, split_statements

EXPECTED_TABLES = {
    "bronze_odoo_crm_lead", "bronze_odoo_res_partner", "bronze_odoo_id_snapshots", "crm_latest_snapshot",
    "silver_crm_opportunities", "dim_crm_tag", "dim_crm_industry", "dim_crm_customer",
    "gold_crm_opportunities", "gold_store_b2b_monthly", "gold_crm_deleted_records", "gold_b2b_contracts",
    "gold_customer_health",
}


def test_every_pipeline_statement_loads():
    con = build_database()
    tables = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
    assert EXPECTED_TABLES <= tables
    assert len(split_statements(PIPELINE_SQL.read_text())) >= len(EXPECTED_TABLES)


def test_fixtures_exist():
    assert (FIXTURES / "odoo" / "ids_crm_lead").is_dir()


def test_silver_dim_and_gold_return_fixture_rows():
    con = build_database()
    silver = con.execute("SELECT opportunity_id, expected_revenue FROM silver_crm_opportunities ORDER BY 1").fetchall()
    assert [r[0] for r in silver] == [1, 3, 4, 5]
    assert dict(silver)[1] == 1200.0  # latest version of opportunity 1
    assert [r[0] for r in con.execute("SELECT customer_id FROM dim_crm_customer ORDER BY 1").fetchall()] == [10, 12]
    gold = con.execute("SELECT opportunity_id, industry, store_id FROM gold_crm_opportunities ORDER BY 1").fetchall()
    assert [g[0] for g in gold] == [1, 3, 4, 5]
    assert gold[0] == (1, "Restaurant", "S04")


def test_array_except_keeps_the_order_and_treats_a_null_second_array_as_empty():
    con = duckdb.connect(":memory:")
    query = adapt("SELECT array_except(t.a, t.b) FROM (VALUES ([5, 1, 3], [1]), ([5, 1], NULL), (NULL, [1])) AS t(a, b)")
    assert [r[0] for r in con.execute(query).fetchall()] == [[5, 3], [5, 1], None]
