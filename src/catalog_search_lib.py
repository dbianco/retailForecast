"""F15 catalog search: the text rule, an offline embedder, cosine ranking and the "why?" fields.

Pure Python and numpy: no pyspark, no network, no Databricks package. The notebook ``07_catalog_vector_index.py``, the app and
the tests import it.

The SQL rule in ``07_catalog_documents.sql`` is the one the workspace runs; ``build_text`` repeats it for the offline path and a
test keeps the two equal (research R2).
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

import numpy as np

BEGIN_MARKER = "-- text rule begin"
END_MARKER = "-- text rule end"
BUCKETS = 512
TOP_K = 10
FIELDS = ("name", "category", "description")


def build_text(name, category, description=None) -> str:
    """Name, category and description, each trimmed, joined by single spaces; a blank or missing part is left out."""
    parts = [str(part).strip() for part in (name, category, description) if part is not None]
    return " ".join(part for part in parts if part)


def extract_text_rule(sql: str) -> str:
    """The text between the begin and end markers (one SELECT). A missing or misplaced marker raises ``ValueError``."""
    lines = [line.strip() for line in sql.splitlines()]
    if BEGIN_MARKER not in lines or END_MARKER not in lines:
        raise ValueError(f"the SQL needs the lines {BEGIN_MARKER!r} and {END_MARKER!r}")
    begin, end = lines.index(BEGIN_MARKER), lines.index(END_MARKER)
    if end < begin:
        raise ValueError("the end marker comes before the begin marker")
    body = "\n".join(sql.splitlines()[begin + 1:end]).strip()
    if not body:
        raise ValueError("the text rule is empty")
    return body


def fold(text) -> str:
    """Lower-case and without accents, so 'Limón' and 'limon' are the same word."""
    decomposed = unicodedata.normalize("NFD", str(text or "").lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def words(text) -> list:
    return re.findall(r"[a-z0-9]+", fold(text))


def _bucket(feature: str) -> tuple:
    digest = hashlib.md5(feature.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % BUCKETS, 1.0 if digest[4] % 2 == 0 else -1.0


def embed(text, buckets: int = BUCKETS) -> np.ndarray:
    """Offline demo embedder: word unigrams plus character 3-grams hashed into signed buckets, L2-normalised.

    It captures spelling overlap, not meaning. The same text always gives the same vector; text with no letters or digits gives
    the zero vector.
    """
    assert buckets == BUCKETS
    vector = np.zeros(BUCKETS, dtype=np.float64)
    for word in words(text):
        features = ["w:" + word]
        padded = f"^{word}$"
        features += ["c:" + padded[i:i + 3] for i in range(len(padded) - 2)]
        for feature in features:
            index, sign = _bucket(feature)
            vector[index] += sign
    norm = np.linalg.norm(vector)
    return vector / norm if norm else vector


def cosine(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    denominator = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / denominator) if denominator else 0.0


def rank(query_vector, rows, limit: int = TOP_K) -> tuple:
    """Rank ``rows`` (dicts with ``product_id`` and ``embedding``) by cosine similarity to ``query_vector``.

    Returns ``(ranked, skipped)``: up to ``limit`` ``(row, score)`` pairs, best first, ties by product id, and the number of rows
    skipped because their embedding is missing or empty.
    """
    scored, skipped = [], 0
    for row in rows:
        embedding = row.get("embedding")
        if embedding is None or len(embedding) == 0:
            skipped += 1
            continue
        scored.append((row, cosine(query_vector, embedding)))
    scored.sort(key=lambda pair: (-pair[1], pair[0]["product_id"]))
    return scored[:limit], skipped


def matched_fields(query, fields: dict) -> list:
    """Names of the fields (in ``FIELDS`` order) that share at least one word with the query, lower-cased and accent-folded."""
    wanted = set(words(query))
    return [name for name in FIELDS if wanted & set(words(fields.get(name)))]


def index_state(description) -> str:
    """``ready``, ``failed`` or ``pending`` from what a Vector Search index ``describe()`` returns."""
    status = (description or {}).get("status") or {}
    if "FAIL" in str(status.get("detailed_state") or "").upper():
        return "failed"
    return "ready" if status.get("ready") is True else "pending"


def sync_when_idle(describe, sync, timeout_seconds: float, poll_seconds: float = 15.0, sleep=None, clock=None):
    """Start a sync only when no update is running (a triggered index rejects ``sync()`` while one is): wait until the index is
    ready, then call ``sync``. A failed index or a wait past ``timeout_seconds`` raises, as in ``wait_for_index``."""
    wait_for_index(describe, timeout_seconds, poll_seconds, sleep, clock)
    sync()


def wait_for_index(describe, timeout_seconds: float, poll_seconds: float = 15.0, sleep=None, clock=None):
    """Poll ``describe()`` until the index is ready. Raises ``RuntimeError`` on a failed index and ``TimeoutError`` when it is
    still pending after ``timeout_seconds``. Returns the last description."""
    import time

    sleep, clock = sleep or time.sleep, clock or time.monotonic
    deadline = clock() + timeout_seconds
    while True:
        description = describe()
        state = index_state(description)
        if state == "ready":
            return description
        if state == "failed":
            raise RuntimeError(f"the index failed: {(description.get('status') or {}).get('message', 'no message')}")
        if clock() >= deadline:
            raise TimeoutError(f"the index was not ready after {timeout_seconds:.0f} seconds")
        sleep(poll_seconds)
