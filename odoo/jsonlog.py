"""Structured JSON logging for the Odoo extract: one JSON object per line, with the API key redacted.

Events are emitted with ``logger.info("name", extra={"event": "name", "fields": {...}})``; use ``emit()``.
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Optional

REDACTED = "***"
LOGGER_NAME = "odoo"


def _redact(value, secret: str):
    """Replace the secret inside strings, recursing through lists, tuples and dicts."""
    if isinstance(value, str):
        return value.replace(secret, REDACTED)
    if isinstance(value, dict):
        return {_redact(k, secret): _redact(v, secret) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_redact(v, secret) for v in value)
    return value


class RedactingFilter(logging.Filter):
    """Masks the secret in the message, its args, the event fields and the exception text."""

    def __init__(self, secret: Optional[str]):
        super().__init__()
        self.secret = secret or ""

    def filter(self, record: logging.LogRecord) -> bool:
        if not self.secret:
            return True
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        record.exc_info = None
        record.msg = _redact(record.msg if isinstance(record.msg, str) else str(record.msg), self.secret)
        if record.args:
            record.args = _redact(record.args, self.secret)
        if record.exc_text:
            record.exc_text = _redact(record.exc_text, self.secret)
        fields = getattr(record, "fields", None)
        if fields:
            record.fields = _redact(fields, self.secret)
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per record: ts (UTC ISO-8601), level, event, then the event fields."""

    def format(self, record: logging.LogRecord) -> str:
        obj = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname.lower(),
            "event": getattr(record, "event", None) or record.getMessage(),
        }
        obj.update(getattr(record, "fields", None) or {})
        exc_text = record.exc_text
        if record.exc_info and not exc_text:
            exc_text = self.formatException(record.exc_info)
        if exc_text:
            obj["exc"] = exc_text
        return json.dumps(obj, ensure_ascii=False, default=str)


def emit(logger: logging.Logger, event: str, level: int = logging.INFO, **fields) -> None:
    logger.log(level, event, extra={"event": event, "fields": fields})


def setup_logging(api_key: Optional[str], stream=None) -> logging.Handler:
    """Send every ``odoo.*`` log record to ``stream`` (default: stderr) as redacted JSON lines."""
    logger = logging.getLogger(LOGGER_NAME)
    for old in list(logger.handlers):
        logger.removeHandler(old)
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RedactingFilter(api_key))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return handler
