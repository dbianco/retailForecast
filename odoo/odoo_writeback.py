"""Write the customer health score of the lakehouse back to Odoo as one contact tag per company (F10).

    python odoo/odoo_writeback.py --warehouse-id <id> [--dry-run] [--db <database>] [--access-mode enforced|open]

Reads ``gold_customer_health`` through a SQL warehouse as a member of ``retail-hq`` (``databricks auth login``), then makes every
scored company carry exactly one of the tags ``Health: high|medium|low`` and removes them from companies without a score. Only
companies whose health tags differ are written, and only health tag ids appear in the commands. The tags must exist already
(``setup_writeback.py``). It uses its own key, ``ODOO_WRITEBACK_API_KEY``. On a workspace deployed with ``access_mode=open``
(F7b, no regional access control) pass ``--access-mode open``, which skips the ``retail-hq`` check.
Exit codes: 0 ok, 1 a company failed or a precondition stopped the run, 2 Odoo or Databricks credentials missing or rejected.
"""
from __future__ import annotations

import argparse
import logging
import os
import re
import sys
import time
from dataclasses import dataclass
from typing import Optional

import odoo_client
from jsonlog import emit, setup_logging
from odoo_client import OdooAuthError, OdooClient, OdooError

logger = logging.getLogger("odoo.writeback")

KEY_VARIABLE = "ODOO_WRITEBACK_API_KEY"
HEALTH_LEVELS = ("high", "medium", "low")
TAG_NAMES = {level: f"Health: {level}" for level in HEALTH_LEVELS}
STATEMENT_TIMEOUT_S = 600  # a stopped warehouse needs a few minutes to start
POLL_S = 2
CREDENTIAL_ERRORS = ("Unauthenticated", "PermissionDenied")  # databricks.sdk.errors, matched by name to import it lazily


class Aborted(Exception):
    """A precondition stopped the run before any write."""

    exit_code = 1


class CredentialsRejected(Aborted):
    exit_code = 2


@dataclass(frozen=True)
class Change:
    partner_id: int
    level: Optional[str]  # None: the company has no score, so its health tags are removed
    removed: list[int]
    added: Optional[int]

    def commands(self) -> list[list[int]]:
        """Odoo x2many commands: 3 unlinks a tag, 4 links one. Both are idempotent."""
        return [[3, tag] for tag in self.removed] + ([[4, self.added]] if self.added else [])

    def fields(self) -> dict:
        return {"customer_id": self.partner_id, "health_level": self.level,
                "removed_tag_ids": self.removed, "added_tag_id": self.added}


# ---- score table ----

def connect_statements():
    """The statement execution API of the workspace that ``databricks auth login`` configured."""
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient().statement_execution


def _state(response) -> str:
    state = response.status.state
    return getattr(state, "value", state)


def query(statements, warehouse_id: str, statement: str, sleep=time.sleep) -> list[list]:
    """Every row of a statement, or :class:`Aborted`: a partial result is never returned."""
    response = statements.execute_statement(statement=statement, warehouse_id=warehouse_id)
    deadline = time.monotonic() + STATEMENT_TIMEOUT_S
    while _state(response) in ("PENDING", "RUNNING"):
        if time.monotonic() >= deadline:
            statements.cancel_execution(response.statement_id)
            raise Aborted(f"the statement did not finish within {STATEMENT_TIMEOUT_S} s")
        sleep(POLL_S)
        response = statements.get_statement(response.statement_id)
    if _state(response) != "SUCCEEDED":
        error = response.status.error
        raise Aborted(f"the statement ended as {_state(response)}: {error.message if error else 'no detail'}")

    manifest = response.manifest
    if manifest.truncated:
        raise Aborted("the result was truncated")
    rows: list[list] = []
    chunks = 0
    chunk = response.result
    while chunk is not None:
        rows.extend(chunk.data_array or [])
        chunks += 1
        following = chunk.next_chunk_index
        chunk = None if following is None else statements.get_statement_result_chunk_n(response.statement_id, following)
    # An empty result may report no chunk at all while the first (empty) one is still returned
    if len(rows) != manifest.total_row_count or (rows and chunks != manifest.total_chunk_count):
        raise Aborted(f"partial result: {len(rows)} of {manifest.total_row_count} rows")
    return rows


def read_scores(statements, warehouse_id: str, catalog: str, schema: str, sleep=time.sleep,
                access_mode: str = "enforced") -> dict[int, str]:
    """``{customer_id: health_level}`` of the whole table. The row filter would hide companies from anyone but retail-hq,
    except in the ``open`` access mode, where it hides nothing."""
    if access_mode != "open":
        member = query(statements, warehouse_id, "SELECT is_account_group_member('retail-hq')", sleep)
        if not member or str(member[0][0]).lower() != "true":
            raise Aborted("the Databricks identity is not a member of retail-hq, so it cannot read every score")
    table = f"{catalog}.{schema}.gold_customer_health"
    rows = query(statements, warehouse_id, f"SELECT customer_id, health_level FROM {table}", sleep)
    if not rows:
        raise Aborted("the score table is empty")
    scores = {int(customer_id): level for customer_id, level in rows}
    if len(scores) != len(rows):
        raise Aborted("the score table has duplicate customer ids")
    unknown = sorted({str(level) for level in scores.values() if level not in HEALTH_LEVELS})
    if unknown:
        raise Aborted(f"unknown health level(s) in the score table: {', '.join(unknown)}")
    return scores


# ---- Odoo ----

def find_tags(client: OdooClient) -> tuple[dict[str, int], set[int]]:
    """``({level: tag id to assign}, every health tag id)``. With several tags of a name the lowest id is assigned."""
    records = client.search_read("res.partner.category", [["name", "in", list(TAG_NAMES.values())]], ["name"])
    ids_by_name: dict[str, list[int]] = {}
    for record in records:
        ids_by_name.setdefault(record["name"], []).append(record["id"])
    missing = [name for name in TAG_NAMES.values() if name not in ids_by_name]
    if missing:
        raise Aborted(f"contact tag(s) missing in Odoo: {', '.join(missing)} (run odoo/setup_writeback.py)")
    wanted = {level: min(ids_by_name[name]) for level, name in TAG_NAMES.items()}
    return wanted, {record["id"] for record in records}


def read_partners(client: OdooClient, scored: list[int], health_ids: set[int]) -> dict[int, list[int]]:
    """``{partner id: tag ids}`` of the scored partners and of the companies carrying a health tag, archived included."""
    domain = [
        ["active", "in", [True, False]],
        "|", ["id", "in", scored],
        "&", ["is_company", "=", True], ["category_id", "in", sorted(health_ids)],
    ]
    # limit=0 is Odoo's explicit "no page limit" for search_read (Odoo 19 JSON-2 passes it through to ORM.search_read,
    # which treats 0 as unlimited). The demo has 150 companies, so this call fits in one round trip; the explicit limit
    # defends read_partners' completeness invariant against a future Odoo default-limit change (FR-008a, FR-012).
    return {r["id"]: r["category_id"] or [] for r in client.search_read("res.partner", domain, ["category_id"], limit=0)}


def plan_changes(scores: dict[int, str], partners: dict[int, list[int]], wanted_ids: dict[str, int],
                 health_ids: set[int]) -> tuple[list[Change], int, list[int]]:
    """``(changes, number of unchanged companies, scored ids that Odoo no longer has)``."""
    changes: list[Change] = []
    unchanged = 0
    for partner_id in sorted(partners):
        level = scores.get(partner_id)
        current = set(partners[partner_id]) & health_ids
        wanted = {wanted_ids[level]} if level else set()
        if current == wanted:
            unchanged += 1
            continue
        changes.append(Change(partner_id, level, sorted(current - wanted), next(iter(wanted - current), None)))
    return changes, unchanged, sorted(set(scores) - set(partners))


def apply_changes(client: OdooClient, changes: list[Change], counts: dict) -> None:
    """One ``write`` per company, so one rejection does not stop the others. A 401 does: the key no longer works."""
    for change in changes:
        try:
            client.write("res.partner", [change.partner_id], {"category_id": change.commands()})
        except OdooError as err:
            if isinstance(err, OdooAuthError) and err.status == 401:
                raise CredentialsRejected(str(err)) from None
            counts["failed"] += 1
            emit(logger, "failed", level=logging.ERROR, customer_id=change.partner_id,
                 status=getattr(err, "status", None), error=str(err))
            continue
        counts["updated"] += 1
        emit(logger, "updated", **change.fields())


def write_back(client: OdooClient, scores: dict[int, str], dry_run: bool, counts: dict) -> None:
    wanted_ids, health_ids = find_tags(client)
    partners = read_partners(client, sorted(scores), health_ids)
    changes, counts["unchanged"], skipped = plan_changes(scores, partners, wanted_ids, health_ids)
    for partner_id in skipped:
        counts["skipped"] += 1
        emit(logger, "skipped", level=logging.WARNING, customer_id=partner_id, reason="not found in Odoo")
    if dry_run:
        for change in changes:
            emit(logger, "would_update", **change.fields())
        counts["updated"] = len(changes)
    else:
        apply_changes(client, changes, counts)


# ---- command line ----

def _identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise argparse.ArgumentTypeError(f"not a plain identifier: {value!r}")
    return value


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write the customer health score back to Odoo as contact tags.")
    parser.add_argument("--dry-run", action="store_true", help="read and plan, send no write")
    parser.add_argument("--warehouse-id", help="SQL warehouse that reads the score (default: DATABRICKS_WAREHOUSE_ID)")
    parser.add_argument("--catalog", type=_identifier, default="workspace")
    parser.add_argument("--schema", type=_identifier, default="retail_demo")
    parser.add_argument("--db", help="Odoo database (default: ODOO_DB); test against a duplicate of the source database")
    parser.add_argument("--access-mode", choices=("enforced", "open"), default="enforced",
                        help=("access_mode of the deployed bundle; open skips the retail-hq membership check. Use it only "
                              "on a bundle deployed with -t open: against an enforced one a non-HQ identity sees part of "
                              "the table and would remove health tags"))
    args = parser.parse_args(argv)
    args.warehouse_id = args.warehouse_id or os.environ.get("DATABRICKS_WAREHOUSE_ID")
    if not args.warehouse_id:
        parser.error("--warehouse-id or DATABRICKS_WAREHOUSE_ID is required")
    return args


def main(argv=None, client: Optional[OdooClient] = None, statements=None, sleep=time.sleep) -> int:
    started = time.monotonic()
    odoo_client._load_dotenv()  # before the options, so odoo/.env can give the warehouse id
    args = parse_args(argv)
    counts = {"updated": 0, "unchanged": 0, "skipped": 0, "failed": 0}
    # Never fall back to ODOO_API_KEY (FR-018): check before OdooClient, which would otherwise read ODOO_API_KEY
    # via the shared extract env loader and use the extract's credentials for the write-back (T017).
    key = os.environ.get(KEY_VARIABLE)
    setup_logging(key)

    def finish(code: int) -> int:
        emit(logger, "run_finished", **counts, exit_code=code, duration_s=round(time.monotonic() - started, 3))
        return code

    def abort(reason: str, code: int) -> int:
        emit(logger, "run_aborted", level=logging.ERROR, reason=reason)
        return finish(code)

    if not key:
        return abort(f"{KEY_VARIABLE} is not set (environment variable or odoo/.env)", 2)
    if client is None:
        client = OdooClient(api_key=key, db=args.db)
    emit(logger, "run_started", mode="dry_run" if args.dry_run else "live", url=client.url, db=client.db)

    if statements is None:
        try:
            statements = connect_statements()
        except Exception as err:  # the SDK raises ValueError and others when it finds no usable credentials
            return abort(f"no Databricks credentials: {err}", 2)
    try:
        scores = read_scores(statements, args.warehouse_id, args.catalog, args.schema, sleep, access_mode=args.access_mode)
    except Aborted as err:
        return abort(str(err), err.exit_code)
    except Exception as err:  # any SDK or transport error: the table could not be read
        code = 2 if type(err).__name__ in CREDENTIAL_ERRORS else 1
        return abort(f"the score table could not be read: {type(err).__name__}: {err}", code)

    try:
        write_back(client, scores, args.dry_run, counts)
    except Aborted as err:
        return abort(str(err), err.exit_code)
    except OdooAuthError as err:
        return abort(str(err), 2)
    except OdooError as err:
        return abort(str(err), 1)
    return finish(1 if counts["failed"] else 0)


if __name__ == "__main__":
    sys.exit(main())
