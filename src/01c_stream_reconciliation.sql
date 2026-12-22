-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 01c - Stream reconciliation views (F12)
-- MAGIC
-- MAGIC Run on demand, as the job `stream_reconciliation` of the `stream/` bundle, once `bronze_sales_stream` exists. It is not
-- MAGIC part of `retail_daily`, which must succeed when the table is absent. **Not run in a workspace yet.**
-- MAGIC
-- MAGIC Who runs it: the identity that deploys and runs `retail_daily` (owner of the schema, `silver_sales` and `dim_store`),
-- MAGIC in `retail-hq`. Another identity needs `USE CATALOG`, `USE SCHEMA`, `CREATE TABLE` on the schema, `SELECT` on
-- MAGIC `silver_sales` and `dim_store`, and `MANAGE` plus `SELECT` on `bronze_sales_stream`.

-- COMMAND ----------

USE CATALOG IDENTIFIER(:catalog);

-- COMMAND ----------

USE SCHEMA IDENTIFIER(:schema);

-- COMMAND ----------

-- Per-store rows without a region column, so HQ only, like bronze_sales
GRANT SELECT ON TABLE bronze_sales_stream TO `retail-hq`; -- noqa: RF05

-- COMMAND ----------

CREATE OR REPLACE VIEW v_sales_batch_vs_stream
COMMENT 'Batch silver_sales against the stream per business day, store and product, for the days that have stream events'
AS SELECT
  c.business_date,
  c.store_id,
  c.product_id,
  st.region,
  c.batch_units,
  c.stream_units,
  c.units_diff,
  c.batch_net_revenue,
  c.stream_net_revenue,
  c.net_revenue_diff,
  c.batch_rows,
  c.is_bad
FROM (
-- comparison:begin
  WITH numbered AS (
    SELECT
      store_id,
      product_id,
      qty,
      unit_price,
      discount_pct,
      -- The UTC date of event_ts, independent of the session time zone
      date_from_unix_date(CAST(floor(unix_millis(event_ts) / 86400000) AS INT)) AS business_date,
      row_number() OVER (PARTITION BY basket_id, product_id ORDER BY kafka_partition, kafka_offset) AS copy_number
    FROM bronze_sales_stream
    WHERE decode_error IS NULL
  ),
  stream_side AS (
    SELECT
      business_date,
      store_id,
      product_id,
      sum(qty) AS units,
      round(sum(qty * unit_price * (1 - discount_pct)), 2) AS net_revenue
    FROM numbered
    WHERE copy_number = 1
    GROUP BY business_date, store_id, product_id
  ),
  batch_side AS (
    SELECT
      sale_date AS business_date,
      store_id,
      product_id,
      sum(units_sold) AS units,
      round(sum(net_revenue), 2) AS net_revenue,
      count(*) AS source_rows
    FROM silver_sales
    WHERE sale_date IN (SELECT business_date FROM stream_side)
    GROUP BY sale_date, store_id, product_id
  ),
  joined AS (
    SELECT
      coalesce(b.business_date, s.business_date) AS business_date,
      coalesce(b.store_id, s.store_id) AS store_id,
      coalesce(b.product_id, s.product_id) AS product_id,
      CAST(coalesce(b.units, 0) AS BIGINT) AS batch_units,
      CAST(coalesce(s.units, 0) AS BIGINT) AS stream_units,
      CAST(coalesce(b.net_revenue, 0) AS DECIMAL(18, 2)) AS batch_net_revenue,
      CAST(coalesce(s.net_revenue, 0) AS DECIMAL(18, 2)) AS stream_net_revenue,
      CAST(coalesce(b.source_rows, 0) AS BIGINT) AS batch_rows
    FROM batch_side AS b
    FULL OUTER JOIN stream_side AS s
      ON b.business_date = s.business_date AND b.store_id = s.store_id AND b.product_id = s.product_id
  )
  SELECT
    business_date,
    store_id,
    product_id,
    batch_units,
    stream_units,
    stream_units - batch_units AS units_diff,
    batch_net_revenue,
    stream_net_revenue,
    CAST(stream_net_revenue - batch_net_revenue AS DECIMAL(18, 2)) AS net_revenue_diff,
    batch_rows,
    stream_units <> batch_units OR abs(stream_net_revenue - batch_net_revenue) > 0.01 * batch_rows AS is_bad
  FROM joined
-- comparison:end
) AS c
LEFT JOIN dim_store AS st ON c.store_id = st.store_id
WHERE retail_can_see_region(st.region);

-- COMMAND ----------

GRANT SELECT ON VIEW v_sales_batch_vs_stream TO `account users`; -- noqa: RF05

-- COMMAND ----------

CREATE OR REPLACE VIEW v_sales_stream_status
COMMENT 'Progress of the stream ingest per topic partition, read by the lag tool'
AS SELECT
  kafka_topic,
  kafka_partition,
  max(kafka_offset) + 1 AS next_offset,
  max(broker_timestamp) AS newest_broker_timestamp,
  max(ingested_at) AS newest_ingested_at,
  count_if(decode_error IS NOT NULL) AS decode_errors,
  -- 0 (producer create time) wins, so a misconfigured topic is visible
  min(timestamp_type) AS timestamp_type
FROM bronze_sales_stream
GROUP BY kafka_topic, kafka_partition;

-- COMMAND ----------

GRANT SELECT ON VIEW v_sales_stream_status TO `retail-hq`; -- noqa: RF05
