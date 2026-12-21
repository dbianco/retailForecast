"""Synchronize managed health tags. Default to simulation."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from odoo_client import OdooClient


def sync(client, scores, dry_run=True):
    labels = ["Health: high", "Health: medium", "Health: low"]
    tags = client.search_read(
        "res.partner.category", [["name", "in", labels]], ["name"]
    )
    ids = {tag["name"]: tag["id"] for tag in tags}
    if len(tags) != 3 or set(ids) != set(labels):
        raise ValueError("Provision one contact tag per health level")
    counts = dict(updated=0, unchanged=0, failed=0, planned=0)
    for customer, level in scores:
        try:
            target = ids["Health: " + level]
            [company] = client.search_read(
                "res.partner",
                [["id", "=", int(customer)], ["is_company", "=", True]],
                ["category_id"],
                context={"active_test": False},
            )
            current = set(company["category_id"]) & set(ids.values())
            if current == {target}:
                counts["unchanged"] += 1
                continue
            if dry_run:
                counts["planned"] += 1
                continue
            commands = [[3, t, 0] for t in sorted(current - {target})]
            if target not in current:
                commands.append([4, target, 0])
            if not client.call(
                "res.partner",
                "write",
                ids=[int(customer)],
                vals={"category_id": commands},
            ):
                raise RuntimeError("Write refused")
            counts["updated"] += 1
        except (RuntimeError, ValueError, KeyError):
            counts["failed"] += 1
    print(json.dumps(counts))
    return counts


if __name__ == "__main__":
    from pyspark.sql import SparkSession

    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    spark = SparkSession.builder.getOrCreate()
    from pyspark.dbutils import DBUtils

    secrets = DBUtils(spark).secrets
    client = OdooClient(
        url=secrets.get("retail-writeback", "url"),
        db=secrets.get("retail-writeback", "db"),
        api_key=secrets.get("retail-writeback", "api-key"),
    )
    scores = spark.table("workspace.retail_demo.gold_customer_health").select(
        "customer_id", "health"
    )
    if sync(client, scores.toLocalIterator(), not args.apply)["failed"]:
        raise SystemExit(1)
