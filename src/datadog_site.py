"""The Datadog sites a key may be sent to (F13b), so that a typo in DD_SITE cannot send it elsewhere.

The list is the "Site Parameter" column of https://docs.datadoghq.com/getting_started/site/ (read 2026-12-23).
Standard library only: the stack's ext.py, the lag publisher, the apply step and the workspace export use it.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

DEFAULT_SITE = "datadoghq.com"
SITES = (
    DEFAULT_SITE,
    "us3.datadoghq.com",
    "us5.datadoghq.com",
    "datadoghq.eu",
    "ddog-gov.com",
    "us2.ddog-gov.com",
    "ap1.datadoghq.com",
    "ap2.datadoghq.com",
    "uk1.datadoghq.com",
)


def check_site(value: str | None) -> str:
    """The site to use: the default when empty, else ``value`` when documented. Raises ``ValueError`` otherwise."""
    site = (value or "").strip() or DEFAULT_SITE
    if site not in SITES:
        raise ValueError(f"DD_SITE is not a documented Datadog site; use one of {', '.join(SITES)}")
    return site


class HttpStatusError(Exception):
    """The API answered with an error status. Holds the status only: no header, no key, no response body."""

    def __init__(self, status: int):
        super().__init__(f"HTTP {status}")
        self.status = status


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key headers to another address."""

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def https_json(method: str, site: str, path: str, headers: dict, body=None, timeout: float = 30):
    """One call to ``https://api.<site><path>``; the parsed JSON answer, or ``HttpStatusError``."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(f"https://api.{check_site(site)}{path}", data=data, method=method,
                                     headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.build_opener(_NoRedirects).open(request, timeout=timeout) as response:
            text = response.read()
    except urllib.error.HTTPError as error:
        raise HttpStatusError(error.code) from None
    return json.loads(text) if text else {}
