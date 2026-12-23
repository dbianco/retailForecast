"""Rules of the catalog search app (F15), apart from the screen and from any backend: see ``contracts/search-api.md``.

A backend has ``query(text, limit) -> BackendResult`` and raises ``BackendSyncing``, ``BackendUnavailable`` or ``BackendExpired``.
Queries are never logged and never put in a message (FR-019).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from catalog_search_lib import TOP_K, matched_fields

MAX_QUERY_LENGTH = 200
OK, EMPTY, TOO_LONG, SYNCING, UNAVAILABLE, EXPIRED = "ok", "empty", "too_long", "syncing", "unavailable", "expired"
INDEX, FALLBACK, OFFLINE = "index", "fallback", "offline"
FALLBACK_BANNER = "a lesson about embeddings, not a Vector Search replacement"
OFFLINE_BANNER = "offline demo (word overlap, not semantic)"
FIELDS_NOTE = "Only product name, category and description are searched: words about margin, price or region filter nothing."
WHY_SENTENCE = "The ranking comes from the meaning of the whole text, not from these words alone."

MESSAGES = {
    EMPTY: "Type what you are looking for.",
    TOO_LONG: f"The search text is longer than {MAX_QUERY_LENGTH} characters. Shorten it.",
    SYNCING: "The catalog index is not ready yet. Try again in a moment.",
    UNAVAILABLE: "The search service is unavailable or waking up. Try again in a moment.",
    EXPIRED: "Your session expired. Reload the page.",
}
STATE_MESSAGES = {
    "provisioning": "The catalog index is provisioning. Try again in a moment.",
    "syncing": "The catalog index is syncing. Try again in a moment.",
    "failed": "The catalog index failed to build. Ask the owner to run the notebook again.",
}


class BackendSyncing(Exception):
    pass


class BackendUnavailable(Exception):
    pass


class BackendExpired(Exception):
    pass


@dataclass
class BackendResult:
    # dicts: product_id, product_name, category, score, search_text and an optional description
    rows: list = field(default_factory=list)
    skipped: int = 0
    state: str = "ready"  # provisioning, syncing, ready or failed


@dataclass(frozen=True)
class SearchResult:
    product_id: str
    product_name: str
    category: str
    score: float
    search_text: str
    matched_fields: tuple


@dataclass
class SearchOutcome:
    status: str
    mode: str
    results: list = field(default_factory=list)
    skipped: int = 0
    message: str = ""


def banner(mode: str) -> str:
    """The label shown on every screen with results of this mode (empty for the managed index)."""
    if mode == FALLBACK:
        return FALLBACK_BANNER
    if mode == OFFLINE:
        return f"{OFFLINE_BANNER}. This is {FALLBACK_BANNER}."
    return ""


def _result(row: dict, query: str) -> SearchResult:
    fields = {"name": row.get("product_name"), "category": row.get("category"), "description": row.get("description")}
    if fields["description"] is None:  # a backend without the column: what follows name and category in the text
        text = (row.get("search_text") or "")
        prefix = " ".join(part for part in (row.get("product_name"), row.get("category")) if part)
        fields["description"] = text[len(prefix):].strip() if text.startswith(prefix) else ""
    return SearchResult(row["product_id"], row.get("product_name") or "", row.get("category") or "",
                        round(float(row["score"]), 3), row.get("search_text") or "", tuple(matched_fields(query, fields)))


def search(backend, query, mode: str, limit: int = TOP_K) -> SearchOutcome:
    """At most ten results, best first (ties by product id). Only status ``ok`` carries results."""
    text = (query or "").strip()
    if not text:
        return SearchOutcome(EMPTY, mode, message=MESSAGES[EMPTY])
    if len(text) > MAX_QUERY_LENGTH:
        return SearchOutcome(TOO_LONG, mode, message=MESSAGES[TOO_LONG])
    try:
        found = backend.query(text, min(limit, TOP_K))
    except BackendSyncing:
        return SearchOutcome(SYNCING, mode, message=MESSAGES[SYNCING])
    except BackendExpired:
        return SearchOutcome(EXPIRED, mode, message=MESSAGES[EXPIRED])
    except Exception:  # no details and no query text on screen or in a log
        return SearchOutcome(UNAVAILABLE, mode, message=MESSAGES[UNAVAILABLE])
    if found.state != "ready":
        status = UNAVAILABLE if found.state == "failed" else SYNCING
        return SearchOutcome(status, mode, message=STATE_MESSAGES.get(found.state, MESSAGES[status]))
    rows = sorted(found.rows, key=lambda row: (-float(row["score"]), row["product_id"]))[:min(limit, TOP_K)]
    return SearchOutcome(OK, mode, [_result(row, text) for row in rows], found.skipped)
