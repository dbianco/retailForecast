import io
import json
import logging

from jsonlog import JsonFormatter, RedactingFilter, emit, setup_logging

KEY = "sk-secret-999"


def make_logger(secret=KEY):
    stream = io.StringIO()
    logger = logging.getLogger("odoo.unit")
    logger.handlers.clear()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RedactingFilter(secret))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger, stream


def lines(stream):
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_event_line_has_common_fields_and_event_fields():
    logger, stream = make_logger()
    emit(logger, "thing", n=3)
    (line,) = lines(stream)
    assert line["event"] == "thing" and line["n"] == 3 and line["level"] == "info" and line["ts"].endswith("+00:00")


def test_key_is_redacted_in_msg_args_fields_and_exception_text():
    logger, stream = make_logger()
    logger.info("plain %s " + KEY, f"arg-{KEY}")
    emit(logger, "ev", error=f"bad {KEY}", nested={"k": [f"x{KEY}"]})
    try:
        raise ValueError(f"boom {KEY}")
    except ValueError:
        logger.exception("failed")
    assert KEY not in stream.getvalue()
    parsed = lines(stream)
    assert "***" in parsed[0]["event"] and parsed[1]["error"] == "bad ***" and parsed[1]["nested"] == {"k": ["x***"]}
    assert "boom ***" in parsed[2]["exc"]


def test_non_string_values_serialise_safely():
    logger, stream = make_logger()
    emit(logger, "ev", obj=object(), when=None, n=1.5, path=__import__("pathlib").Path("/x"))
    (line,) = lines(stream)
    assert line["n"] == 1.5 and line["when"] is None and line["path"] == "/x" and line["obj"].startswith("<object")


def test_filter_without_secret_is_a_no_op():
    logger, stream = make_logger(secret=None)
    emit(logger, "ev", a="b")
    assert lines(stream)[0]["a"] == "b"


def test_non_string_message_is_coerced():
    logger, stream = make_logger()
    logger.info(12345)
    assert lines(stream)[0]["event"] == "12345"


def test_setup_logging_is_idempotent_and_writes_to_the_given_stream():
    stream = io.StringIO()
    setup_logging(KEY, stream)
    setup_logging(KEY, stream)
    emit(logging.getLogger("odoo.extract"), "ping")
    assert len(lines(stream)) == 1
