"""Backends of the catalog search app (F15). None imports a Databricks package at module load.

- ``LocalBackend``: offline demo over the sample products CSV, ranked with the hashing embedder (word overlap, not semantic).
- ``VectorBackend``: the fallback, ranks ``dim_product_embedding`` in memory with the signed-in user's token.
- ``IndexBackend``: the managed Vector Search index, queried with the signed-in user's token.

Errors become ``BackendSyncing``, ``BackendUnavailable`` or ``BackendExpired`` with no query text and no stack trace.
Not run against a workspace: see ``specs/015-vector-search-catalog/gates.md``.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

from catalog_search_lib import build_text, embed, index_state, rank
from search_service import BackendExpired, BackendResult, BackendUnavailable

IDENTIFIER = re.compile(r"^[A-Za-z0-9_]+$")
ENDPOINT_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
AUTHORIZATION_ERROR = re.compile(r"invalid access token|token (is )?expired|unauthorized|\b401\b|\b403\b", re.I)
PRODUCTS_CSV = Path(__file__).resolve().parent.parent.parent / "data" / "products" / "products.csv"
LOCAL_LABEL = "offline demo (word overlap, not semantic)"


def map_error(error: Exception) -> Exception:
    if AUTHORIZATION_ERROR.search(str(error)):
        return BackendExpired("session expired")
    return BackendUnavailable("service unavailable")


class LocalBackend:
    label = LOCAL_LABEL

    def __init__(self, products_csv=PRODUCTS_CSV):
        with open(products_csv, newline="", encoding="utf-8") as handle:
            products = list(csv.DictReader(handle))
        self._rows = []
        for product in products:
            text = build_text(product["product_name"], product["category"], product.get("description"))
            self._rows.append({"product_id": product["product_id"], "product_name": product["product_name"],
                               "category": product["category"], "description": product.get("description") or None,
                               "search_text": text, "embedding": embed(text)})

    def query(self, text: str, limit: int) -> BackendResult:
        ranked, skipped = rank(embed(text), self._rows, limit)
        return BackendResult([{**{k: v for k, v in row.items() if k != "embedding"}, "score": score} for row, score in ranked],
                             skipped)


class VectorBackend:
    """``connect`` returns a DB-API connection (``:name`` parameters); ``embed_text`` embeds the query with the model that built
    the stored vectors (the notebook records it in the ``model`` column)."""

    def __init__(self, connect, catalog: str, schema: str, embed_text=None):
        for name in (catalog, schema):
            if not IDENTIFIER.match(name):
                raise ValueError(f"not a valid catalog or schema name: {name!r}")
        self._connect = connect
        self._prefix = f"{catalog}.{schema}"
        self._embed_text = embed_text or self._embed_with_warehouse

    def _run(self, sql: str, parameters: dict | None = None) -> list:
        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, parameters or {})
                return [tuple(row) for row in cursor.fetchall()]

    def _embed_with_warehouse(self, text: str, model: str) -> list:
        if not ENDPOINT_NAME.match(model or ""):
            raise ValueError("the stored model name is not a valid endpoint name")
        rows = self._run(f"SELECT ai_query('{model}', :text, returnType => 'ARRAY<FLOAT>')", {"text": text})
        return list(rows[0][0])

    def query(self, text: str, limit: int) -> BackendResult:
        try:
            stored = self._run(
                "SELECT e.product_id, c.product_name, c.category, c.description, e.search_text, e.embedding, e.model "
                f"FROM {self._prefix}.dim_product_embedding AS e "
                f"LEFT JOIN {self._prefix}.dim_product_catalog AS c ON e.product_id = c.product_id")
            rows = [{"product_id": r[0], "product_name": r[1] or r[4], "category": r[2], "description": r[3], "search_text": r[4],
                     "embedding": list(r[5]) if r[5] is not None else None} for r in stored]
            models = {r[6] for r in stored if r[5] is not None}
            if not rows:
                raise BackendUnavailable("no vectors")
            if not models:  # every vector is missing: nothing can be ranked, and every product is counted as skipped
                return BackendResult([], len(rows))
            if len(models) != 1:
                raise BackendUnavailable("the stored vectors come from more than one model")
            vector = self._embed_text(text, models.pop())
        except BackendUnavailable:
            raise
        except Exception as error:
            raise map_error(error) from None
        ranked, skipped = rank(vector, rows, limit)
        return BackendResult([{**{k: v for k, v in row.items() if k != "embedding"}, "score": score} for row, score in ranked],
                             skipped)


def _state(description: dict) -> str:
    """``ready``, ``failed``, ``provisioning`` or ``syncing`` for the screen."""
    state = index_state(description)
    if state != "pending":
        return state
    detail = str(((description or {}).get("status") or {}).get("detailed_state") or "").upper()
    return "provisioning" if "PROVISION" in detail else "syncing"


class IndexBackend:
    """``index`` has ``describe()`` and ``similarity_search(query_text, columns, num_results)``, as a Vector Search index does."""

    COLUMNS = ["product_id", "product_name", "category", "search_text"]

    def __init__(self, index):
        self._index = index

    def query(self, text: str, limit: int) -> BackendResult:
        try:
            state = _state(self._index.describe())
            if state != "ready":
                return BackendResult(state=state)
            answer = self._index.similarity_search(query_text=text, columns=self.COLUMNS, num_results=limit)
            names = [column["name"] for column in answer["manifest"]["columns"]]
            rows = []
            for values in answer["result"]["data_array"]:
                row = dict(zip(names, values))
                row["score"] = row.pop("score", values[-1])
                rows.append(row)
        except Exception as error:
            raise map_error(error) from None
        return BackendResult(rows)


def index_from_environment(user_token: str, host: str, endpoint: str, index_name: str):
    """The user's own index handle. ``databricks-vectorsearch`` is imported here, so tests and the offline app need none."""
    from databricks.vector_search.client import VectorSearchClient

    client = VectorSearchClient(workspace_url=host, personal_access_token=user_token, disable_notice=True)
    return client.get_index(endpoint_name=endpoint, index_name=index_name)


def sql_connect_from_environment(user_token: str, host: str, warehouse_id: str):
    host = host.replace("https://", "").rstrip("/")

    def connect():
        from databricks import sql

        return sql.connect(server_hostname=host, http_path=f"/sql/1.0/warehouses/{warehouse_id}", access_token=user_token)

    return connect
