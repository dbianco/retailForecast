# Databricks notebook source
# MAGIC %md
# MAGIC # 01 - Generate synthetic retail data
# MAGIC
# MAGIC Writes a fictional retail chain's data as CSV files into the Unity Catalog volume
# MAGIC `/Volumes/workspace/retail_demo/raw`:
# MAGIC
# MAGIC | Folder | Content |
# MAGIC | --- | --- |
# MAGIC | `stores/` | 12 stores across 6 regions |
# MAGIC | `products/` | 40 products in 5 categories |
# MAGIC | `promotions/` | Promotions, including ones scheduled after the last sales date |
# MAGIC | `sales/` | Daily units and revenue per store and product, one file per month |
# MAGIC | `inventory/` | Daily closing stock, deliveries and stock-out flag per store and product, one file per month |
# MAGIC
# MAGIC The data is synthetic. It has weekly and yearly seasonality (Southern Hemisphere summer),
# MAGIC holiday effects, promotion lift, growth and a few deliberately bad rows so the pipeline's
# MAGIC data quality rules have something to catch.
# MAGIC
# MAGIC The same file also runs locally: `python 01_generate_data.py ./data`

# COMMAND ----------

import sys

from generate_data_lib import MONTHS_TO_WRITE, generate


def output_dir() -> str:
    """Volume path on Databricks, CLI argument or ./data locally."""
    try:
        dbutils.widgets.text("output_dir", "/Volumes/workspace/retail_demo/raw")  # noqa: F821
        return dbutils.widgets.get("output_dir")  # noqa: F821
    except NameError:
        return sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "./data"


# COMMAND ----------

out = output_dir()
tables = generate(out)
months = sorted(tables["sales"]["sale_date"].str[:7].unique())
if MONTHS_TO_WRITE:
    months = months[:MONTHS_TO_WRITE]
print(f"Wrote {len(tables['stores'])} stores, {len(tables['products'])} products, {len(tables['promotions'])} promotions, "
      f"{len(tables['sales']):,} sales rows and {len(tables['inventory']):,} inventory rows in {len(months)} monthly files each to {out}")
