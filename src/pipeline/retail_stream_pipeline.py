# Databricks notebook source
# F12 workspace path: the standalone continuous pipeline `retail_stream_pipeline` (stream/databricks.yml). It only fills
# `bronze_sales_stream` from Confluent Cloud. Source options and columns come from stream_ingest_lib (importable through
# the pipeline's root_path, src/), the same code the local runner uses. **Not run in a workspace yet.**

from pyspark import pipelines as dp

import stream_ingest_lib as ingest


@dp.table(
    name="bronze_sales_stream",
    comment="Sales line events as received from Kafka, one row per record. Appended only",
    # A full refresh must not drop history that the topic no longer holds.
    table_properties={"pipelines.reset.allowed": "false"},
)
# Warn only: a record that cannot be decoded is kept with its reason and raw bytes, and counted here.
@dp.expect("decoded", "decode_error IS NULL")
def bronze_sales_stream():
    settings = ingest.settings_from_secrets(lambda key: dbutils.secrets.get(ingest.SECRET_SCOPE, key))
    source = ingest.read_kafka(spark, settings, ingest.WORKSPACE_JAAS_PREFIX)
    return ingest.to_bronze(source, settings)
