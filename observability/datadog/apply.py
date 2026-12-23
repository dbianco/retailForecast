"""`make datadog-apply` (F13b): create or update the committed Datadog dashboard and monitor. NOT RUN against Datadog.

The dashboard is matched by exact title, the monitor by exact name and the tag ``managed_by:retail-f13b``. Two matches
of either change nothing. Nothing is deleted and no other object is touched. Keys and site come from
``observability/local/.env`` only, never from the shell.

Exit codes: 0 done, 1 failure, 2 configuration.
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from datadog_site import HttpStatusError, check_site, https_json  # noqa: E402

SETTINGS = ROOT / "observability" / "local" / ".env"
TAG = "managed_by:retail-f13b"
PAGE = 100


class ApplyError(Exception):
    """A step failed. The message holds the object's name and the status, never a key or a header."""


class ConfigurationError(Exception):
    pass


def settings(path: Path) -> dict:
    values: dict = {}
    if path.is_file():
        for line in path.read_text().splitlines():
            key, separator, value = line.partition("=")
            if separator and not key.lstrip().startswith("#"):
                values[key.strip()] = value.strip()
    return values


class Api:
    def __init__(self, site: str, api_key: str, app_key: str, send=https_json):
        self.site, self.send = site, send
        self.headers = {"DD-API-KEY": api_key, "DD-APPLICATION-KEY": app_key}

    def call(self, method: str, path: str, name: str, body=None):
        try:
            return self.send(method, self.site, path, self.headers, body)
        except HttpStatusError as error:
            raise ApplyError(f"{name}: HTTP {error.status}") from None
        except (urllib.error.URLError, OSError, ValueError) as error:
            raise ApplyError(f"{name}: {type(error).__name__}") from None

    def dashboards(self, title: str) -> list:
        found, start = [], 0
        while True:
            page = self.call("GET", f"/api/v1/dashboard?count={PAGE}&start={start}", title).get("dashboards", [])
            found += [item["id"] for item in page if item.get("title") == title]
            if len(page) < PAGE:
                return found
            start += PAGE

    def monitors(self, name: str) -> list:
        found, number = [], 0
        while True:
            query = urllib.parse.urlencode({"monitor_tags": TAG, "page": number, "page_size": PAGE})
            page = self.call("GET", f"/api/v1/monitor?{query}", name)
            found += [item["id"] for item in page if item.get("name") == name and TAG in item.get("tags", [])]
            if len(page) < PAGE:
                return found
            number += 1


def apply(api: Api, dashboard: dict, monitor: dict, echo=print) -> None:
    # Both are looked up before either is changed.
    objects = (("dashboard", dashboard["title"], dashboard, api.dashboards(dashboard["title"]), "/api/v1/dashboard"),
               ("monitor", monitor["name"], monitor, api.monitors(monitor["name"]), "/api/v1/monitor"))
    for kind, name, _, matches, _ in objects:
        if len(matches) > 1:
            raise ApplyError(f"{kind} {name}: {len(matches)} matches, nothing changed")
    for kind, name, body, matches, path in objects:
        if matches:
            api.call("PUT", f"{path}/{matches[0]}", f"{kind} {name}", body)
            echo(f"updated {kind} {name}")
        else:
            api.call("POST", path, f"{kind} {name}", body)
            echo(f"created {kind} {name}")


def main(path: Path = SETTINGS, send=https_json) -> int:
    values = settings(path)
    try:
        missing = [name for name in ("DD_API_KEY", "DD_APP_KEY") if not values.get(name)]
        if missing:
            raise ConfigurationError(f"set {', '.join(missing)} in observability/local/.env")
        try:
            site = check_site(values.get("DD_SITE"))
        except ValueError as error:
            raise ConfigurationError(str(error)) from None
        dashboard = json.loads((HERE / "retail-full.json").read_text())
        monitor = json.loads((HERE / "monitor.json").read_text())
        apply(Api(site, values["DD_API_KEY"], values["DD_APP_KEY"], send), dashboard, monitor)
    except ConfigurationError as error:
        print(error, file=sys.stderr)
        return 2
    except ApplyError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
