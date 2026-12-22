"""Change records in Lakebase Postgres, written by the app's service principal. All values are bound parameters; the order,
the lock and the immutability of the records are enforced by ``schema.sql``."""
from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from dataclasses import asdict, fields
from datetime import date
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from review_service import AlreadyApproved, ChangeRecord, InvalidInput, LineChanged, NewRecord, Unavailable

LOG = logging.getLogger(__name__)
SCHEMA_SQL = Path(__file__).resolve().parent / "schema.sql"
COLUMNS = [f.name for f in fields(NewRecord)]
SELECT = f"SELECT {', '.join(COLUMNS)}, created_at FROM forecast_review.change_record"
INSERT = (f"INSERT INTO forecast_review.change_record ({', '.join(COLUMNS)}) "
          f"VALUES ({', '.join(f'%({c})s' for c in COLUMNS)}) RETURNING {', '.join(COLUMNS)}, created_at")
CONNECT_TIMEOUT_SECONDS = 30


def _record(row: dict) -> ChangeRecord:
    return ChangeRecord(**{**row, "request_id": str(row["request_id"])})


class PostgresChangeStore:
    """``pool`` is a ``psycopg_pool.ConnectionPool``: its ``connection()`` context commits on success and rolls back on error."""

    def __init__(self, pool):
        self._pool = pool

    @contextmanager
    def _connection(self):
        try:
            with self._pool.connection() as connection:
                yield connection
        except psycopg.Error as error:  # includes the pool timeout while the database wakes up
            LOG.error("change store failed: %s", type(error).__name__)
            raise Unavailable("The data store of the change records is unavailable or waking up. Nothing was saved.") from error

    def ensure_schema(self) -> None:
        with self._connection() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(hashtext('forecast_review.schema'))")
            connection.execute(SCHEMA_SQL.read_text())

    def records(self, store_id: str, week_start: date) -> list[ChangeRecord]:
        with self._connection() as connection:
            cursor = connection.cursor(row_factory=dict_row)
            cursor.execute(f"{SELECT} WHERE store_id = %s AND week_start = %s ORDER BY category, version", (store_id, week_start))
            return [_record(row) for row in cursor.fetchall()]

    def find_request(self, request_id: str, user_name: str) -> ChangeRecord | None:
        with self._connection() as connection:
            cursor = connection.cursor(row_factory=dict_row)
            cursor.execute(f"{SELECT} WHERE request_id = %s AND created_by = %s", (request_id, user_name))
            row = cursor.fetchone()
            return _record(row) if row else None

    def append(self, record: NewRecord) -> ChangeRecord:
        conflict = None
        with self._connection() as connection:
            try:
                with connection.transaction():
                    cursor = connection.cursor(row_factory=dict_row)
                    cursor.execute(INSERT, asdict(record))
                    return _record(cursor.fetchone())
            except psycopg.Error as error:
                if not (isinstance(error, psycopg.errors.UniqueViolation) or error.sqlstate in ("FR001", "FR002")):
                    raise
                conflict = error
        # The same request may have been stored by a concurrent submit: then it is not a conflict
        stored = self.find_request(record.request_id, record.created_by)
        if stored:
            return stored
        if conflict.sqlstate == "FR001" or conflict.diag.constraint_name == "change_record_one_approval":
            raise AlreadyApproved("This line is already approved and cannot change.") from conflict
        if conflict.diag.constraint_name == "change_record_request_key":
            raise InvalidInput("The request identifier is not valid.") from conflict
        raise LineChanged("The line changed since it was shown. Reload before saving.") from conflict


def lakebase_pool():
    """Connection pool to Lakebase for the deployed app. PGHOST, PGDATABASE, PGUSER, PGPORT and PGSSLMODE come from the app's
    ``postgres`` resource, ENDPOINT_NAME from ``app.yaml``. Each new connection gets a short-lived token as its password, and
    connections are replaced before the token expires. Not verified in a workspace (gate G2)."""
    from databricks.sdk import WorkspaceClient
    from psycopg_pool import ConnectionPool

    workspace = WorkspaceClient()
    endpoint = os.environ["ENDPOINT_NAME"]

    class TokenConnection(psycopg.Connection):
        @classmethod
        def connect(cls, conninfo="", **kwargs):
            kwargs["password"] = workspace.postgres.generate_database_credential(endpoint=endpoint).token
            return super().connect(conninfo, **kwargs)

    conninfo = psycopg.conninfo.make_conninfo(
        host=os.environ["PGHOST"], dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"],
        port=os.environ.get("PGPORT", "5432"), sslmode=os.environ.get("PGSSLMODE", "require"),
    )
    return ConnectionPool(conninfo, connection_class=TokenConnection, min_size=1, max_size=5, max_lifetime=45 * 60,
                          timeout=CONNECT_TIMEOUT_SECONDS, check=ConnectionPool.check_connection, open=True)
