"""Create what the health score write-back needs in Odoo, once, with the admin key (F10).

    python odoo/setup_writeback.py [--db <database>]

Creates, only when absent, the contact tags ``Health: high|medium|low``, the group ``Health write-back`` and its two access rows
(contacts: read and write; contact tags: read). All are standard records, no custom module. It creates no user and no API key:
do that in Odoo (see the README). Uses ``ODOO_API_KEY``. Exit codes: 0 ok, 1 an Odoo error, 2 credentials missing or rejected.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import Optional

import odoo_client
from jsonlog import emit, setup_logging
from odoo_client import OdooAuthError, OdooClient, OdooError
from odoo_writeback import TAG_NAMES

logger = logging.getLogger("odoo.writeback_setup")

GROUP_NAME = "Health write-back"
# model: the rights of the group on it
ACCESS = {
    "res.partner": {"perm_read": True, "perm_write": True, "perm_create": False, "perm_unlink": False},
    "res.partner.category": {"perm_read": True, "perm_write": False, "perm_create": False, "perm_unlink": False},
}


def ensure(client: OdooClient, model: str, domain: list, vals: dict) -> int:
    """Id of the first record matching ``domain``; created from ``vals`` when there is none."""
    found = client.search_read(model, domain, ["id"])
    if found:
        return min(r["id"] for r in found)
    record_id = client.create(model, [vals])[0]
    emit(logger, "created", model=model, name=vals["name"], id=record_id)
    return record_id


def setup(client: OdooClient) -> None:
    for name in TAG_NAMES.values():
        ensure(client, "res.partner.category", [["name", "=", name]], {"name": name})
    group_id = ensure(client, "res.groups", [["name", "=", GROUP_NAME]], {"name": GROUP_NAME})
    for model, rights in ACCESS.items():
        records = client.search_read("ir.model", [["model", "=", model]], ["id"])
        if not records:
            raise OdooError(f"model {model} not found in Odoo")
        model_id = records[0]["id"]
        ensure(client, "ir.model.access", [["group_id", "=", group_id], ["model_id", "=", model_id]],
               {"name": f"{GROUP_NAME}: {model}", "model_id": model_id, "group_id": group_id, **rights})


def main(argv=None, client: Optional[OdooClient] = None) -> int:
    parser = argparse.ArgumentParser(description="Create the tags, group and access rows of the health score write-back.")
    parser.add_argument("--db", help="Odoo database (default: ODOO_DB)")
    args = parser.parse_args(argv)
    odoo_client._load_dotenv()
    key = os.environ.get("ODOO_API_KEY")
    setup_logging(key)
    if client is None:
        if not key:
            emit(logger, "setup_aborted", level=logging.ERROR, reason="ODOO_API_KEY (an administrator's) is not set")
            return 2
        client = OdooClient(api_key=key, db=args.db)
    try:
        setup(client)
    except OdooAuthError as err:
        emit(logger, "setup_aborted", level=logging.ERROR, reason=str(err))
        return 2
    except OdooError as err:
        emit(logger, "setup_aborted", level=logging.ERROR, reason=str(err))
        return 1
    emit(logger, "setup_finished", db=client.db)
    return 0


if __name__ == "__main__":
    sys.exit(main())
