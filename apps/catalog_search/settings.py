"""Settings of the catalog search app, read from the environment (a local ``.env`` that stays out of version control).

See ``contracts/search-api.md``. Never the ``DEFAULT`` profile, in any mode.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

IDENTIFIER = re.compile(r"^[A-Za-z0-9_]+$")
MODES = ("index", "fallback", "offline")


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    mode: str = "offline"
    host: str = ""
    profile: str = ""
    warehouse_id: str = ""
    catalog: str = "workspace"
    schema: str = "retail_demo"
    vs_endpoint: str = "retail-demo-vs"
    vs_index: str = "dim_product_catalog_index"


def load_env_file(path) -> dict:
    """``KEY=value`` lines of a ``.env`` file; blank lines and ``#`` comments are skipped. A missing file gives ``{}``."""
    path = Path(path)
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


def load(environ: dict) -> Settings:
    mode = (environ.get("CATALOG_SEARCH_MODE") or "offline").strip().lower()
    if mode not in MODES:
        raise SettingsError(f"CATALOG_SEARCH_MODE must be one of {', '.join(MODES)}")
    profile = (environ.get("DATABRICKS_PROFILE") or "").strip()
    if profile.upper() == "DEFAULT":
        raise SettingsError("DATABRICKS_PROFILE must not be DEFAULT: name another profile")
    catalog = environ.get("CATALOG") or "workspace"
    schema = environ.get("SCHEMA") or "retail_demo"
    for label, value in (("CATALOG", catalog), ("SCHEMA", schema)):
        if not IDENTIFIER.match(value):
            raise SettingsError(f"{label} may hold only letters, digits and underscores")
    host = (environ.get("DATABRICKS_HOST") or "").strip()
    warehouse_id = (environ.get("WAREHOUSE_ID") or "").strip()
    settings = Settings(mode, host, profile, warehouse_id, catalog, schema, environ.get("VS_ENDPOINT") or "retail-demo-vs",
                        environ.get("VS_INDEX") or "dim_product_catalog_index")
    if mode != "offline":
        missing = [name for name, value in (("DATABRICKS_HOST", settings.host), ("DATABRICKS_PROFILE", profile)) if not value]
        if mode == "fallback" and not settings.warehouse_id:
            missing.append("WAREHOUSE_ID")
        if missing:
            raise SettingsError(f"mode {mode} needs {', '.join(missing)}")
    return settings
