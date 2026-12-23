"""The two HTTP calls of the demo and the warehouse read of the feature row.

Databricks libraries are imported only on the workspace path. The workspace read has not been run: see
``specs/020-forecast-client/gates.md``.
"""
from __future__ import annotations

import configparser
import os
import re
from dataclasses import asdict
from urllib.parse import urlsplit, urlunsplit

import requests

from demo_service import Key, NotReachable, RowRead, TimedOut

TIMEOUT_SECONDS = 60
PERMISSION_ERROR = re.compile(r"PERMISSION_DENIED|INSUFFICIENT_PERMISSIONS|\b401\b|\b403\b", re.I)
HOST_MISMATCH = "DATABRICKS_HOST is not the host of the profile"


class HostMismatch(Exception):
    pass


def invoke(settings, key: Key) -> tuple[int, str]:
    """One attempt, no retry, no redirect."""
    headers = {"Authorization": f"Bearer {settings.token}"} if settings.token else {}
    try:
        response = requests.post(settings.url, json={"dataframe_records": [asdict(key)]}, headers=headers,
                                 timeout=TIMEOUT_SECONDS, allow_redirects=False)
    except requests.exceptions.ReadTimeout:
        raise TimedOut from None
    except requests.exceptions.RequestException:
        raise NotReachable from None
    return response.status_code, response.text


def _standin_row(settings, key: Key) -> RowRead:
    parts = urlsplit(settings.url)
    url = urlunsplit((parts.scheme, parts.netloc, "/feature-row", "", ""))
    try:
        response = requests.get(url, params=asdict(key), timeout=TIMEOUT_SECONDS, allow_redirects=False)
        if response.status_code == 404:
            return RowRead(None, "no row")
        if response.status_code != 200:
            return RowRead(None, "read failed")
        return RowRead(response.json())
    except (requests.exceptions.RequestException, ValueError):
        return RowRead(None, "read failed")


def _host_name(host: str) -> str:
    """The host and port of a workspace URL, with or without its scheme."""
    parts = urlsplit(host if "://" in host else f"https://{host}")
    return parts.netloc.rpartition("@")[2].lower()


def _profile_host(profile: str) -> str:
    """The host written in the profile. The SDK's own answer would let ``DATABRICKS_HOST`` override it."""
    path = os.path.expanduser(os.environ.get("DATABRICKS_CONFIG_FILE") or "~/.databrickscfg")
    # As in the SDK, a named profile does not inherit the keys of [DEFAULT].
    config = configparser.ConfigParser(interpolation=None, default_section="")
    config.read(path, encoding="utf-8")
    return _host_name(config.get(profile, "host", fallback=""))


def connect(settings):
    """A warehouse connection with the identity of the named profile, only to the host of that profile."""
    from databricks import sql
    from databricks.sdk import WorkspaceClient

    host = _profile_host(settings.profile)
    if not host or host != _host_name(settings.host):
        raise HostMismatch
    client = WorkspaceClient(profile=settings.profile, host=f"https://{host}")
    header = client.config.authenticate().get("Authorization", "")
    return sql.connect(server_hostname=host, http_path=f"/sql/1.0/warehouses/{settings.warehouse_id}",
                       access_token=header.removeprefix("Bearer "))


def _table_row(settings, key: Key) -> RowRead:
    if not (settings.host and settings.profile and settings.warehouse_id):
        return RowRead(None, "not configured")
    # The names are validated by the settings; the values are bound parameters.
    query = (f"SELECT * FROM {settings.catalog}.{settings.schema}.pos_forecast_features "
             "WHERE store_id = :store_id AND product_id = :product_id AND feature_date = :feature_date")
    parameters = {"store_id": key.store_id, "product_id": key.product_id, "feature_date": key.sale_date}
    try:
        with connect(settings) as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, parameters)
                rows = cursor.fetchall()
                columns = [column[0] for column in cursor.description or []]
    except HostMismatch:
        return RowRead(None, HOST_MISMATCH)
    except Exception as error:  # the platform's error classes vary
        return RowRead(None, "no permission" if PERMISSION_ERROR.search(str(error)) else "read failed")
    if not rows:
        return RowRead(None, "no row")
    return RowRead(dict(zip(columns, rows[0])))


def read_row(settings, key: Key) -> RowRead:
    return _standin_row(settings, key) if settings.standin else _table_row(settings, key)
