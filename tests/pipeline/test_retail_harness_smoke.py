"""Smoke test of the retail DuckDB harness on the real src/pipeline/retail_pipeline.sql (F6 research R13)."""
import pytest

from retail_harness import RETAIL_SQL, RetailPipeline


@pytest.fixture
def retail():
    p = RetailPipeline()
    yield p
    p.close()


def test_existing_retail_tables_build(retail):
    retail.add_dims()
    retail.add_sales()
    retail.add_sales([{"sale_date": "2026-11-30", "store_id": None, "product_id": "P001", "units_sold": 3,
                       "unit_price": 2.0, "discount_pct": 0.0, "net_revenue": 6.0, "source_file": "bad.csv",
                       "ingested_at": "2026-12-01 06:00:00"}])
    retail.run()
    names = [st.name for st in retail.statements]
    for table in ("silver_sales", "gold_daily_sales", "gold_promo_lift"):
        assert table in names
    assert retail.dropped["silver_sales", "store_present"] == 1
    assert len(retail.dicts("silver_sales")) == 8
    assert len(retail.dicts("gold_daily_sales")) == 8
    assert len(retail.dicts("gold_promo_lift")) == 2  # one row per product and discount level


def test_pipeline_parameters_fail_loudly():
    text = RETAIL_SQL.read_text(encoding="utf-8") + "\nCREATE OR REFRESH MATERIALIZED VIEW x AS SELECT ${lead} AS y;\n"
    p = RetailPipeline(sql_text=text)
    try:
        with pytest.raises(AssertionError, match=r"\$\{"):
            p.run()
    finally:
        p.close()


def test_accepts_every_forecast_shape_and_the_empty_placeholder():
    for shape in ("f4", "f5", "pre_f4"):
        p = RetailPipeline(forecast_shape=shape)
        try:
            p.add_dims()
            p.add_sales()
            p.run()
            assert p.dicts("gold_demand_forecast") == []
        finally:
            p.close()
