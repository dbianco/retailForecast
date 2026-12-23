# Databricks notebook source
# MAGIC %md
# MAGIC # 07 - Catalog search: documents, then a Vector Search index or fallback vectors (F15)
# MAGIC
# MAGIC Run **by hand** (there is no job task, so `retail_daily` never depends on it). The widget `mode` picks the path:
# MAGIC
# MAGIC - `index`: builds `dim_product_catalog`, then the endpoint `retail-demo-vs` and the Delta Sync index
# MAGIC   `dim_product_catalog_index` (managed embeddings) when absent, triggers a sync, waits and prints the final state.
# MAGIC - `fallback`: builds `dim_product_catalog`, then writes one vector per product to `dim_product_embedding` with `ai_query`.
# MAGIC
# MAGIC Both steps are safe to repeat. The text of each document comes from the marked SELECT of `07_catalog_documents.sql`.
# MAGIC **Not run in a workspace yet**: see `specs/015-vector-search-catalog/gates.md`.
# MAGIC `databricks-vectorsearch` is installed unpinned because the smoke test has not run (gates.md U1).

# COMMAND ----------

# MAGIC %pip install -q databricks-vectorsearch

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

import os
import re
from pathlib import Path

from catalog_search_lib import extract_text_rule, sync_when_idle, wait_for_index

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "retail_demo")
dbutils.widgets.dropdown("mode", "index", ["index", "fallback"])
dbutils.widgets.text("vs_endpoint", "retail-demo-vs")
dbutils.widgets.text("vs_index", "dim_product_catalog_index")
dbutils.widgets.text("index_embedding_endpoint", "databricks-gte-large-en")
dbutils.widgets.text("fallback_embedding_endpoint", "databricks-gte-large-en")
dbutils.widgets.text("sync_timeout_minutes", "30")
CATALOG, SCHEMA, MODE = (dbutils.widgets.get(n) for n in ("catalog", "schema", "mode"))
VS_ENDPOINT, VS_INDEX = dbutils.widgets.get("vs_endpoint"), dbutils.widgets.get("vs_index")
INDEX_MODEL, FALLBACK_MODEL = dbutils.widgets.get("index_embedding_endpoint"), dbutils.widgets.get("fallback_embedding_endpoint")
SYNC_TIMEOUT = float(dbutils.widgets.get("sync_timeout_minutes")) * 60

for _label, _value, _pattern in [("catalog", CATALOG, r"[A-Za-z0-9_]+"), ("schema", SCHEMA, r"[A-Za-z0-9_]+"),
                                 ("vs_index", VS_INDEX, r"[A-Za-z0-9_]+"), ("vs_endpoint", VS_ENDPOINT, r"[A-Za-z0-9_.-]+"),
                                 ("index_embedding_endpoint", INDEX_MODEL, r"[A-Za-z0-9_.-]+"),
                                 ("fallback_embedding_endpoint", FALLBACK_MODEL, r"[A-Za-z0-9_.-]+")]:
    assert re.fullmatch(_pattern, _value), f"not a valid {_label}: {_value!r}"
assert MODE in ("index", "fallback"), f"mode must be index or fallback, not {MODE!r}"


def fq(name: str) -> str:
    return f"{CATALOG}.{SCHEMA}.{name}"


CATALOG_TABLE, EMBEDDING_TABLE = fq("dim_product_catalog"), fq("dim_product_embedding")
INDEX_NAME = fq(VS_INDEX)

# COMMAND ----------

# The same column lists are in 05c_apply_access.sql, which creates the tables first so that they can be granted;
# tests/catalog_search/test_catalog_bundle.py keeps the two equal. The change data feed is what a Delta Sync index needs.
CATALOG_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS {table} (
  product_id STRING,
  product_name STRING,
  category STRING,
  description STRING,
  search_text STRING
) TBLPROPERTIES (delta.enableChangeDataFeed = true)
"""
EMBEDDING_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS {table} (
  product_id STRING,
  search_text STRING,
  embedding ARRAY<FLOAT>,
  model STRING,
  built_at TIMESTAMP
)
"""

# COMMAND ----------

# Common step: the documents. dim_product has no description column yet, so the inputs carry a NULL string.
spark.sql(CATALOG_TABLE_DDL.format(table=CATALOG_TABLE))
spark.sql(f"""
CREATE OR REPLACE TEMPORARY VIEW catalog_inputs AS
SELECT product_id, product_name, category, CAST(NULL AS STRING) AS description FROM {fq("dim_product")}
""")

# In a Git folder the working directory is the notebook's folder. The whole file is never run, only the marked SELECT.
SQL_FILE = Path(os.getcwd()) / "07_catalog_documents.sql"
TEXT_RULE = extract_text_rule(SQL_FILE.read_text())
spark.sql(f"INSERT OVERWRITE {CATALOG_TABLE} {TEXT_RULE}")
documents = spark.table(CATALOG_TABLE)
print(f"{CATALOG_TABLE}: {documents.count()} documents, {documents.filter('search_text IS NULL').count()} with no text")

# COMMAND ----------

if MODE == "index":
    from databricks.vector_search.client import VectorSearchClient

    client = VectorSearchClient(disable_notice=True)
    existing = {e["name"] for e in client.list_endpoints().get("endpoints", [])}
    if VS_ENDPOINT not in existing:
        print(f"creating endpoint {VS_ENDPOINT}")
        client.create_endpoint_and_wait(name=VS_ENDPOINT, endpoint_type="STANDARD")
    if client.index_exists(endpoint_name=VS_ENDPOINT, index_name=INDEX_NAME):
        index = client.get_index(endpoint_name=VS_ENDPOINT, index_name=INDEX_NAME)
        print(f"index {INDEX_NAME} exists: waiting for any running update, then triggering a sync")
        sync_when_idle(index.describe, index.sync, SYNC_TIMEOUT)
    else:
        print(f"creating index {INDEX_NAME} (its first sync starts by itself)")
        index = client.create_delta_sync_index(
            endpoint_name=VS_ENDPOINT, index_name=INDEX_NAME, source_table_name=CATALOG_TABLE, primary_key="product_id",
            pipeline_type="TRIGGERED", embedding_source_column="search_text", embedding_model_endpoint_name=INDEX_MODEL)
    final = wait_for_index(index.describe, SYNC_TIMEOUT)
    print("final state:", final.get("status"))
else:
    spark.sql(EMBEDDING_TABLE_DDL.format(table=EMBEDDING_TABLE))
    # One statement: if the model endpoint fails, the old vectors stay. The query embeds with the same endpoint (column model).
    spark.sql(f"""
    INSERT OVERWRITE {EMBEDDING_TABLE}
    SELECT product_id, search_text, ai_query('{FALLBACK_MODEL}', search_text, returnType => 'ARRAY<FLOAT>') AS embedding,
           '{FALLBACK_MODEL}' AS model, current_timestamp() AS built_at
    FROM {CATALOG_TABLE}
    """)
    vectors = spark.table(EMBEDDING_TABLE)
    print(f"{EMBEDDING_TABLE}: {vectors.count()} rows, {vectors.filter('embedding IS NULL').count()} with no vector, "
          f"model {FALLBACK_MODEL}")
