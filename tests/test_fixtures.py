"""The fixture dataset keeps the shape the other tests rely on (2 stores, 3 products, 120 days)."""


def test_two_stores_and_three_products(stores, products):
    assert len(stores) == 2
    assert len(products) == 3


def test_sales_cover_120_days_for_every_store_and_product(sales):
    assert sales["sale_date"].nunique() == 120
    assert len(sales) == 720
    assert sales.groupby(["store_id", "product_id"]).size().eq(120).all()


def test_sales_have_no_deliberate_bad_rows(sales):
    assert sales["store_id"].notna().all()
    assert (sales["units_sold"] >= 0).all()


def test_sales_columns_match_the_pipeline_input(sales):
    expected = ["sale_date", "store_id", "product_id", "units_sold", "unit_price", "discount_pct", "net_revenue"]
    assert list(sales.columns) == expected


def test_promotions_only_reference_fixture_products(products, promotions):
    assert set(promotions["product_id"]) <= set(products["product_id"])


def test_promotions_mix_chain_wide_regional_and_future(sales, promotions):
    assert promotions["region"].isna().any()
    assert promotions["region"].notna().any()
    assert (promotions["start_date"] > sales["sale_date"].max()).any()
