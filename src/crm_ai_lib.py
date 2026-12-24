"""F16: the fill of the AI results on CRM notes. No pyspark and no network, so tests and the demo run it on DuckDB.

The database is reached through ``query(sql, args=None) -> rows`` (``args`` are ``:name`` parameter markers, so model output
is never spliced into SQL) and the model through ``call(items, settings) -> results``, where an item is
``(input_hash, input_text, kind)`` and a result ``(input_hash, response, error)``.
"""
from __future__ import annotations

from typing import NamedTuple

SCHEMA = "workspace.retail_demo"
SETTINGS_BEGIN = "-- settings begin"
SETTINGS_END = "-- settings end"
SENTIMENTS = ("positive", "neutral", "negative")
CHUNK_SIZE = 20

SENTIMENT_CACHE = f"{SCHEMA}.gold_opportunity_sentiment_cache"
DIGEST_CACHE = f"{SCHEMA}.gold_weekly_at_risk_digest_cache"
RUN_LOG = f"{SCHEMA}.crm_ai_run_log"
SENTIMENT_INPUT = f"{SCHEMA}.v_crm_sentiment_input"
DIGEST_INPUT = f"{SCHEMA}.v_crm_digest_input"
OPPORTUNITIES = f"{SCHEMA}.gold_crm_opportunities"


class Settings(NamedTuple):
    model: str
    temperature: float
    max_tokens: int
    sentiment_prompt: str
    digest_prompt: str
    model_pin: str

    def prompt(self, kind: str) -> str:
        return {"sentiment": self.sentiment_prompt, "digest": self.digest_prompt}[kind]


def extract_settings_block(setup_sql: str) -> str:
    """The ``crm_ai_settings`` statement between the two markers. A missing or misplaced marker raises ``ValueError``."""
    lines = setup_sql.splitlines()
    stripped = [line.strip() for line in lines]
    if SETTINGS_BEGIN not in stripped or SETTINGS_END not in stripped:
        raise ValueError(f"the SQL needs the lines {SETTINGS_BEGIN!r} and {SETTINGS_END!r}")
    begin, end = stripped.index(SETTINGS_BEGIN), stripped.index(SETTINGS_END)
    body = "\n".join(lines[begin + 1:end]).strip().rstrip(";")
    if not body:
        raise ValueError("the settings block is empty or its markers are in the wrong order")
    return body


def read_settings(query) -> Settings:
    (row,) = query(f"SELECT {', '.join(Settings._fields)} FROM {SCHEMA}.crm_ai_settings")
    return Settings(*row)


def sql_literal(text: str) -> str:
    """A Spark SQL string literal."""
    escaped = text.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


def build_request_sql(settings: Settings, kind: str, view_name: str) -> str:
    """One ``ai_query`` per row of ``view_name`` (``input_hash``, ``input_text``). The text is read as data."""
    return (
        f"SELECT input_hash, ai_query({sql_literal(settings.model)}, concat({sql_literal(settings.prompt(kind))}, input_text), "
        f"modelParameters => named_struct('temperature', CAST({float(settings.temperature)} AS DOUBLE), "
        f"'max_tokens', {int(settings.max_tokens)}), failOnError => false) AS answer FROM {view_name}"
    )


def unpack_answers(rows) -> list[tuple]:
    """``(input_hash, response, error)`` per row of the request. With ``failOnError => false`` the ``answer`` struct has the
    fields ``result`` and ``errorMessage`` (verified on Free Edition on 2026-12-24); ``response`` does not exist, and reading it
    made the first run fail on every call."""
    return [(row["input_hash"], row["answer"]["result"], row["answer"]["errorMessage"]) for row in rows]


def accept_answer(kind: str, response: str | None, error: str | None) -> str | None:
    """The value to store, or None for a failed item."""
    if error is not None or response is None:
        return None
    if kind == "sentiment":
        word = response.lower().strip(" \t\r\n\"'.")
        return word if word in SENTIMENTS else None
    return response.strip() or None


def chunks(items: list, size: int = CHUNK_SIZE):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def require_all_regions(query) -> None:
    """Stop unless this identity sees every region (FR-017): a partial read would prune and fill from partial rows.

    The deployed function answers: true only for ``retail-hq`` in the enforced access mode, true for everyone in open mode.
    """
    (row,) = query(f"SELECT {SCHEMA}.retail_can_see_region(CAST(NULL AS STRING))")
    if row[0] is not True:
        raise PermissionError("the CRM AI fill needs an identity that sees all regions (retail-hq): nothing was changed")


def check_outcome(calls: int, failed: int) -> None:
    """The task fails only when calls were attempted and every one of them failed."""
    if calls > 0 and failed >= calls:
        raise RuntimeError(f"all {calls} AI calls failed: nothing was stored")


def _count(query, sql: str, args: dict | None = None) -> int:
    (row,) = query(sql, args)
    return int(row[0])


def _prune(query, pin: str) -> int:
    removed = 0
    for table in (SENTIMENT_CACHE, DIGEST_CACHE):
        removed += _count(query, f"SELECT count(*) FROM {table} WHERE model_pin <> :pin", {"pin": pin})
        query(f"DELETE FROM {table} WHERE model_pin <> :pin", {"pin": pin})
    return removed


def _refresh_regions(query) -> None:
    """Give each stored label the current region of its opportunity. No AI call."""
    moved: dict = {}
    for opportunity_id, region in query(
            f"SELECT DISTINCT c.opportunity_id, o.region FROM {SENTIMENT_CACHE} AS c "
            f"JOIN {OPPORTUNITIES} AS o ON c.opportunity_id = o.opportunity_id WHERE c.region IS DISTINCT FROM o.region"):
        moved.setdefault(region, []).append(int(opportunity_id))
    for region, ids in moved.items():
        id_list = ", ".join(str(i) for i in ids)
        query(f"UPDATE {SENTIMENT_CACHE} SET region = :region WHERE opportunity_id IN ({id_list})", {"region": region})


def _call_in_chunks(call, settings: Settings, items: list, store, emit) -> tuple[int, int]:
    """Call the model chunk by chunk and store each chunk at once. Returns ``(calls, failed)``."""
    calls = failed = 0
    for chunk in chunks(items):
        calls += len(chunk)
        try:
            results = call(chunk, settings)
        except Exception as error:  # a query-level error (quota, endpoint) fails this chunk only
            failed += len(chunk)
            emit(f"crm_ai: a request of {len(chunk)} items failed: {str(error)[:300]}")
            continue
        accepted = {}
        for input_hash, response, error in results:
            value = accept_answer(chunk[0][2], response, error)
            if value is not None:
                accepted[input_hash] = value
            elif error:
                emit(f"crm_ai: an item failed: {str(error)[:300]}")
        failed += len(chunk) - len(accepted)
        if accepted:
            store(accepted)
    return calls, failed


def _values(accepted: dict) -> tuple[str, dict]:
    rows = ", ".join(f"(:h{n}, :v{n})" for n in range(len(accepted)))
    args = {}
    for n, (input_hash, value) in enumerate(accepted.items()):
        args[f"h{n}"], args[f"v{n}"] = input_hash, value
    return f"(VALUES {rows}) AS v(input_hash, value)", args


def _insert_sentiment(query, pin: str, source: str, args: dict) -> None:
    """Insert a label for every current opportunity whose text is in ``source`` and that has none for this pin."""
    query(
        f"INSERT INTO {SENTIMENT_CACHE} (opportunity_id, content_hash, model_pin, sentiment, region, labelled_at) "
        f"SELECT i.opportunity_id, i.content_hash, :pin, v.value, i.region, current_timestamp() "
        f"FROM {SENTIMENT_INPUT} AS i JOIN {source} ON i.content_hash = v.input_hash "
        f"WHERE NOT EXISTS (SELECT 1 FROM {SENTIMENT_CACHE} AS c WHERE c.opportunity_id = i.opportunity_id "
        f"AND c.content_hash = i.content_hash AND c.model_pin = :pin)",
        {"pin": pin, **args})


def _fill_sentiment(query, call, settings: Settings, emit) -> tuple[int, int, int]:
    """Returns ``(calls, failed, reused)``: one call per distinct text that has no stored label."""
    pin = {"pin": settings.model_pin}
    missing = (f"FROM {SENTIMENT_INPUT} AS i WHERE NOT EXISTS (SELECT 1 FROM {SENTIMENT_CACHE} AS c "
               f"WHERE c.opportunity_id = i.opportunity_id AND c.content_hash = i.content_hash AND c.model_pin = :pin)")
    # A label already stored for the same text is copied, without a call
    _insert_sentiment(query, settings.model_pin, (
        f"(SELECT content_hash AS input_hash, min(sentiment) AS value FROM {SENTIMENT_CACHE} "
        f"WHERE model_pin = :pin GROUP BY content_hash) AS v"), {})
    reused = _count(query, f"SELECT count(*) FROM {SENTIMENT_INPUT}") - _count(query, f"SELECT count(*) {missing}", pin)
    items = [(content_hash, text, "sentiment") for content_hash, text in query(
        f"SELECT DISTINCT i.content_hash, i.input_text {missing} ORDER BY i.content_hash", pin)]

    def store(accepted):
        source, args = _values(accepted)
        _insert_sentiment(query, settings.model_pin, source, args)

    calls, failed = _call_in_chunks(call, settings, items, store, emit)
    return calls, failed, reused


def _fill_digest(query, call, settings: Settings, emit) -> tuple[int, int, int]:
    """Returns ``(calls, failed, reused)``: one call per region whose rows of this week have no stored digest."""
    stored = (f"EXISTS (SELECT 1 FROM {DIGEST_CACHE} AS c WHERE c.week_start = i.week_start AND c.region = i.region "
              f"AND c.input_hash = i.input_hash AND c.model_pin = :pin)")
    pin = {"pin": settings.model_pin}
    reused = _count(query, f"SELECT count(*) FROM {DIGEST_INPUT} AS i WHERE {stored}", pin)
    items = [(input_hash, text, "digest") for input_hash, text in query(
        f"SELECT DISTINCT i.input_hash, i.input_text FROM {DIGEST_INPUT} AS i WHERE NOT {stored} ORDER BY i.input_hash", pin)]

    def store(accepted):
        source, args = _values(accepted)
        query(
            f"INSERT INTO {DIGEST_CACHE} (week_start, region, input_hash, model_pin, digest, customer_names, produced_at) "
            f"SELECT i.week_start, i.region, i.input_hash, :pin, v.value, i.customer_names, current_timestamp() "
            f"FROM {DIGEST_INPUT} AS i JOIN {source} ON i.input_hash = v.input_hash WHERE NOT {stored}",
            {**pin, **args})

    calls, failed = _call_in_chunks(call, settings, items, store, emit)
    return calls, failed, reused


def run_fill(query, call, setup_sql: str, emit=print) -> dict:
    """Produce the missing labels and digests (contracts/job.md). Returns the counts of the run log row."""
    require_all_regions(query)
    query(extract_settings_block(setup_sql))  # a standalone run publishes a changed setting before it prunes
    settings = read_settings(query)
    removed = _prune(query, settings.model_pin)
    _refresh_regions(query)
    sentiment_calls, sentiment_failed, sentiment_reused = _fill_sentiment(query, call, settings, emit)
    digest_calls, digest_failed, digest_reused = _fill_digest(query, call, settings, emit)
    counts = {
        "model_pin": settings.model_pin,
        "sentiment_calls": sentiment_calls,
        "digest_calls": digest_calls,
        "reused": sentiment_reused + digest_reused,
        "removed": removed,
        "failed": sentiment_failed + digest_failed,
    }
    query(f"INSERT INTO {RUN_LOG} (run_at, {', '.join(counts)}) "
          f"VALUES (current_timestamp(), {', '.join(f':{name}' for name in counts)})", counts)
    emit(f"crm_ai run: {counts}")
    check_outcome(sentiment_calls + digest_calls, counts["failed"])
    return counts
