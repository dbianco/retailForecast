"""Settings of the prediction demo: the environment over the root ``.env`` (contracts/configuration.md of F14b).

An empty value means not set. No message holds a secret value. Never the ``DEFAULT`` profile.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
STANDIN_URL = "http://127.0.0.1:8077/invocations"
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
IDENTIFIER = re.compile(r"^[A-Za-z0-9_]+$")
NAMES = ("FORECAST_ENDPOINT_URL", "FORECAST_ENDPOINT_TOKEN", "DATABRICKS_HOST", "DATABRICKS_PROFILE", "WAREHOUSE_ID",
         "CATALOG", "SCHEMA")
URL_PROBLEM = "FORECAST_ENDPOINT_URL must be an https URL (http only for this machine) without credentials in it"


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    url: str = STANDIN_URL
    token: str = field(default="", repr=False)
    standin: bool = True
    host: str = ""
    profile: str = ""
    warehouse_id: str = ""
    catalog: str = "workspace"
    schema: str = "retail_demo"

    @property
    def origin(self) -> str:
        """Where the feature row comes from: the stand-in's own, or the offline table of a workspace."""
        return "standin" if self.standin else "offline_table"


def read_environment(env_file=None, environ=None) -> dict:
    """The demo's settings from ``.env`` and, winning over it, the environment."""
    values = {}
    path = Path(env_file if env_file is not None else ENV_FILE)
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            values[name.strip()] = value.strip().strip("'\"")
    environ = os.environ if environ is None else environ
    values.update({name: value for name, value in environ.items() if value.strip()})
    return {name: value for name, value in values.items() if name in NAMES and value.strip()}


def _is_standin(url: str) -> bool:
    """Checks the URL rules and says whether the host is this machine."""
    try:
        parts = urlsplit(url)
        host = parts.hostname
        parts.port  # noqa: B018 - raises on a port that is not a number
    except ValueError:
        raise SettingsError(URL_PROBLEM) from None
    local = host in LOCAL_HOSTS
    if not host or "@" in parts.netloc or not (parts.scheme == "https" or (local and parts.scheme == "http")):
        raise SettingsError(URL_PROBLEM)
    return local


def load(environ: dict) -> Settings:
    values = {name: (environ.get(name) or "").strip() for name in NAMES}
    url = values["FORECAST_ENDPOINT_URL"] or STANDIN_URL
    standin = _is_standin(url)
    token = values["FORECAST_ENDPOINT_TOKEN"]
    if token and not all("!" <= character <= "~" for character in token):
        raise SettingsError("FORECAST_ENDPOINT_TOKEN must be printable characters without spaces")
    if not token and not standin:
        raise SettingsError("FORECAST_ENDPOINT_TOKEN is required for an endpoint on another machine")
    if values["DATABRICKS_PROFILE"].upper() == "DEFAULT":
        raise SettingsError("DATABRICKS_PROFILE must not be DEFAULT: name another profile")
    catalog = values["CATALOG"] or "workspace"
    schema = values["SCHEMA"] or "retail_demo"
    for name, value in (("CATALOG", catalog), ("SCHEMA", schema)):
        if not IDENTIFIER.match(value):
            raise SettingsError(f"{name} may hold only letters, digits and underscores")
    return Settings(url, token, standin, values["DATABRICKS_HOST"], values["DATABRICKS_PROFILE"], values["WAREHOUSE_ID"],
                    catalog, schema)
