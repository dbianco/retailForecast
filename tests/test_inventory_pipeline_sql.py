"""silver_inventory expectations (FR-007), run in DuckDB through the SQL harness."""
from sql_harness import build_pipeline_inventory_db


def test_bronze_keeps_every_file_row_with_lineage():
    con = build_pipeline_inventory_db()
    assert con.execute("SELECT COUNT(*) FROM bronze_inventory").fetchone()[0] == 6
    row = con.execute("SELECT source_file, ingested_at FROM bronze_inventory LIMIT 1").fetchone()
    assert row[0].endswith("inventory_2026_11.csv") and row[1] is not None


def test_silver_drops_rows_missing_store_product_or_date_and_negative_stock():
    con = build_pipeline_inventory_db()
    # The fixture file has 6 rows: 2 valid, then no store, no product, no date and negative stock
    assert con.execute("SELECT COUNT(*) FROM bronze_inventory").fetchone()[0] == 6
    kept = con.execute(
        "SELECT store_id, product_id, closing_stock, is_stockout FROM silver_inventory ORDER BY store_id, product_id"
    ).fetchall()
    assert kept == [("S01", "P001", 10, False), ("S01", "P002", 0, True)]


def test_silver_declares_the_four_drop_row_expectations():
    from sql_harness import RETAIL_PIPELINE_SQL, split_statements

    statement = next(s for s in split_statements(RETAIL_PIPELINE_SQL.read_text()) if "TABLE silver_inventory" in s)
    for rule in ["store_id IS NOT NULL", "product_id IS NOT NULL", "inventory_date IS NOT NULL", "closing_stock >= 0"]:
        assert f"EXPECT ({rule}) ON VIOLATION DROP ROW" in statement
    assert "is_stockout" in statement
