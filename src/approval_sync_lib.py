"""Copy of approved lines from the registered Lakebase catalog to ``gold_forecast_approved`` (F9), used by
``06_sync_approvals.py``. Insert-only: approved lines never change, so a line already in the target is left as it is.

``query(sql)`` runs one statement and returns its rows as sequences.
"""
from __future__ import annotations

import re

IDENTIFIER = re.compile(r"^[A-Za-z0-9_]+$")
SOURCE_SCHEMA = "forecast_review"
SOURCE_VIEW = "approved_line"
TARGET_TABLE = "gold_forecast_approved"
KEY = ("store_id", "category", "week_start")
SOURCE_COLUMNS = (
    "store_id", "region", "category", "week_start", "model_value", "forecast_p10", "forecast_p90", "approved_value",
    "was_adjusted", "latest_reason", "adjusted_by", "adjusted_at", "approved_by", "approved_at", "forecast_run_id",
)
# The target is row filtered: an identity outside retail-hq would not see existing rows and would insert them again
GUARD_SQL = "SELECT assert_true(is_account_group_member('retail-hq'), 'The sync must run as a member of retail-hq')"


def insert_sql(source: str, target: str) -> str:
    columns = ", ".join(SOURCE_COLUMNS)
    match = " AND ".join(f"t.{c} = s.{c}" for c in KEY)
    return (f"INSERT INTO {target} ({columns}, synced_at) "
            f"SELECT {columns}, current_timestamp() FROM {source} AS s "
            f"WHERE NOT EXISTS (SELECT 1 FROM {target} AS t WHERE {match})")


def source_view_exists(query, review_catalog: str) -> bool:
    """False when the app never created its schema or view. A missing catalog makes ``SHOW SCHEMAS`` fail, on purpose."""
    if SOURCE_SCHEMA not in [row[0] for row in query(f"SHOW SCHEMAS IN {review_catalog}")]:
        return False
    return SOURCE_VIEW in [row[1] for row in query(f"SHOW TABLES IN {review_catalog}.{SOURCE_SCHEMA}")]


def sync(query, catalog: str, schema: str, review_catalog: str, log=print, access_mode: str = "enforced") -> int:
    """Insert the approved lines that are not yet published. Returns the number of inserted rows.

    ``access_mode`` is the bundle's (F7b): ``open`` skips the ``retail-hq`` guard, because there the row filter hides nothing.
    """
    if access_mode not in ("enforced", "open"):
        raise ValueError(f"access_mode must be 'enforced' or 'open', not {access_mode!r}")
    for name in (catalog, schema, review_catalog):
        if not IDENTIFIER.match(name):
            raise ValueError(f"not a valid catalog or schema name: {name!r}")
    if access_mode == "enforced":
        query(GUARD_SQL)
    source = f"{review_catalog}.{SOURCE_SCHEMA}.{SOURCE_VIEW}"
    target = f"{catalog}.{schema}.{TARGET_TABLE}"
    if not source_view_exists(query, review_catalog):
        log(f"{source} does not exist: the app has not started yet. Nothing to copy.")
        return 0

    def count(table: str) -> int:
        return query(f"SELECT count(*) FROM {table}")[0][0]

    source_rows, before = count(source), count(target)
    query(insert_sql(source, target))
    inserted = count(target) - before
    log(f"source rows: {source_rows}, inserted rows: {inserted}")
    return inserted
