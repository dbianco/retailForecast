"""F12 local reconciliation: ``make f12-reconcile``. Runs the view's comparison in local Spark.

``bronze_sales_stream`` is the local table of the ingest; ``silver_sales`` is ``data/sales/`` filtered by the rules of the
pipeline's ``silver_sales``. Exit codes: 0 report printed (bad rows included), 1 failure, 2 configuration.
"""
from __future__ import annotations

import importlib.util
import logging
import sys
from pathlib import Path

from stream_reconcile_lib import comparison_sql

ROOT = Path(__file__).resolve().parent.parent
# The DROP ROW expectations of silver_sales in src/pipeline/retail_pipeline.sql; a test keeps them in step.
SILVER_SALES_FILTER = "store_id IS NOT NULL AND units_sold >= 0 AND sale_date IS NOT NULL"
SALES_SCHEMA = ("sale_date DATE, store_id STRING, product_id STRING, units_sold INT, unit_price DOUBLE, "
                "discount_pct DOUBLE, net_revenue DOUBLE")
SHOWN_BAD_ROWS = 20

log = logging.getLogger("stream_reconcile")


def _runner():
    """The ingest script (its name starts with a digit): Spark session, table location and settings."""
    spec = importlib.util.spec_from_file_location("stream_ingest_runner", Path(__file__).with_name("01b_stream_ingest.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def report(spark, table: str) -> None:
    events = spark.read.format("delta").load(table)
    events.createOrReplaceTempView("bronze_sales_stream")
    spark.read.csv(str(ROOT / "data" / "sales"), header=True, schema=SALES_SCHEMA).where(
        SILVER_SALES_FILTER).createOrReplaceTempView("silver_sales")
    summary = spark.sql(
        "SELECT count(*) AS total, count(decode_error) AS errors, "
        "max(unix_millis(ingested_at) - unix_millis(broker_timestamp)) / 1000 AS lag FROM bronze_sales_stream").first()
    print(f"table rows: {summary['total']}, decode_error rows: {summary['errors']}, "
          f"maximum ingested_at - broker_timestamp: {summary['lag']} s")
    comparison = spark.sql(comparison_sql()).cache()
    totals = comparison.selectExpr(
        "count(DISTINCT business_date) AS days", "count(*) AS total", "count_if(is_bad) AS bad").first()
    if totals["total"] == 0:
        print("no comparable days: no events ingested yet")
        return
    print(f"comparable days: {totals['days']}, rows: {totals['total']}, bad rows: {totals['bad']}")
    if totals["bad"]:
        comparison.where("is_bad").orderBy("business_date", "store_id", "product_id").show(SHOWN_BAD_ROWS, truncate=False)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("py4j").setLevel(logging.WARNING)
    runner = _runner()
    try:
        runner.check_runtime()
        stream_dir = runner.resolve_stream_dir(runner.load_env().get("STREAM_DIR") or runner.ingest.DEFAULT_STREAM_DIR)
        table = runner.table_path(stream_dir)
        if not (table / "_delta_log").is_dir():
            print(f"no comparable days: no events ingested yet (no table at {table})")
            return 0
        report(runner.build_spark(stream_dir), str(table))
    except runner.ingest.ConfigurationError as error:
        log.error("%s", error)
        return 2
    except Exception as error:
        log.error("reconciliation failed: %s", str(error).split("\n")[0])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
