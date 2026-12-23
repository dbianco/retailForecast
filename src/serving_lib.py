"""Forecast serving helpers (F14): the served feature window, pure pandas.

Imported by the notebooks of F14 and packaged with the served model, beside ``forecast_lib.py``. It needs no Spark,
MLflow or ``databricks-sdk``: what talks to the workspace takes a client as an argument.
"""
from __future__ import annotations

import hashlib
import logging
import re
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from forecast_lib import FEATURES, HORIZON, enforce_interval, model_input

LOG = logging.getLogger(__name__)

KEY_COLUMNS = ["store_id", "product_id", "feature_date"]
FEATURE_COLUMNS = (
    KEY_COLUMNS
    + [name for name in FEATURES if name not in KEY_COLUMNS]
    + ["last_sales_date", "build_id"]
)


def feature_window(features: pd.DataFrame, last_sales_date, build_id: str) -> pd.DataFrame:
    """The rows of ``pos_forecast_features``: the last HORIZON days with sales and the HORIZON days after them.

    ``features`` is the output of ``add_features``, so the values are those of training and of the daily forecast.
    ``feature_date`` is text (``YYYY-MM-DD``) because the online lookup is an exact match on the three keys.
    """
    last = pd.Timestamp(last_sales_date).normalize()
    first_day, last_day = last - pd.Timedelta(days=HORIZON - 1), last + pd.Timedelta(days=HORIZON)
    window = features[features["sale_date"].between(first_day, last_day)].copy()
    window["feature_date"] = window["sale_date"].dt.strftime("%Y-%m-%d")
    window["last_sales_date"] = last.date()
    window["build_id"] = build_id
    return window[FEATURE_COLUMNS].reset_index(drop=True)


# ---- request checks and scoring ----

REQUEST_FIELDS = ["store_id", "product_id", "sale_date"]
# Names columns of the training frame (the label frame), not of the table. FeatureLookup joins them to the table's primary
# key (store_id, product_id, feature_date) by position and type, not by name, so sale_date stands in for feature_date; the
# client's FeatureLookup documentation says so. tests/test_serving_model.py pins the position and the type.
LOOKUP_KEY = REQUEST_FIELDS
LOOKUP_FEATURES = [name for name in FEATURES if name not in LOOKUP_KEY]
LABEL = "label"  # the dummy column that create_training_set requires; nothing is trained on it
NEVER_NULL = ["category", "dow"]  # empty only when the lookup found no row: NaN lags are valid


class RequestError(ValueError):
    """A request that gets no forecast. The served model maps it to INVALID_PARAMETER_VALUE."""


def _is_date(value) -> bool:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _keys(frame: pd.DataFrame) -> str:
    return "; ".join(", ".join(str(v) for v in row) for row in frame[REQUEST_FIELDS].head(5).itertuples(index=False))


def check_request(frame: pd.DataFrame, first_date: str, last_date: str) -> None:
    """The checks of research R6, in order, each over every record: one bad record fails the whole request.

    A lookup with no row would hand empty features to the models, which accept them and return a number, so it is
    detected here.
    """
    for field in REQUEST_FIELDS:
        if field not in frame.columns or frame[field].isna().any():
            raise RequestError(f"missing field: {field}")
    bad = [v for v in frame["sale_date"] if not _is_date(v)]
    if bad:
        raise RequestError(f"sale_date must be YYYY-MM-DD, got {bad[0]!r}")
    outside = frame[(frame["sale_date"] < first_date) | (frame["sale_date"] > last_date)]
    if len(outside):
        raise RequestError(f"feature date out of horizon: {outside['sale_date'].iloc[0]} is not in "
                           f"{first_date} to {last_date}")
    present = [name for name in NEVER_NULL if name in frame.columns]
    empty = frame[frame[present].isna().any(axis=1)] if present else frame.iloc[0:0]
    if len(empty):
        raise RequestError(f"no features for store_id, product_id, sale_date: {_keys(empty)}")
    absent = [name for name in FEATURES if name not in frame.columns]
    if absent:
        raise RequestError(f"feature schema differs from training: missing {', '.join(absent)}")


def score(frame: pd.DataFrame, point_model, low_model, high_model, first_date: str, last_date: str) -> pd.DataFrame:
    """``forecast_units``, ``p10`` and ``p90`` for looked-up rows, computed as section 4 of the daily forecast does."""
    check_request(frame, first_date, last_date)
    features = model_input(frame)
    forecast = point_model.predict(features).round(1)
    low, high = enforce_interval(forecast, low_model.predict(features), high_model.predict(features))
    return pd.DataFrame({"forecast_units": forecast, "p10": low, "p90": high})


def label_frame(window: pd.DataFrame) -> pd.DataFrame:
    """One row per store and product at the window's first date: the frame the training set is built from."""
    first = window.loc[window["feature_date"] == window["feature_date"].min(), ["store_id", "product_id", "feature_date"]]
    frame = first.drop_duplicates().rename(columns={"feature_date": "sale_date"}).reset_index(drop=True)
    frame[LABEL] = 0.0
    return frame


# ---- deploy ----

CODE_FILES = ("serving_lib.py", "forecast_lib.py", "calendar_constants.py")  # shipped with the served model
VERSION_TAGS = ("point_version", "p10_version", "p90_version", "first_date", "last_date", "code_hash")


class DeployError(RuntimeError):
    pass


def code_hash(directory) -> str:
    digest = hashlib.sha256()
    for name in CODE_FILES:
        content = (Path(directory) / name).read_bytes()
        digest.update(f"{name}:{len(content)}:".encode() + content)
    return digest.hexdigest()


FAILED_UPDATES = ("UPDATE_FAILED", "UPDATE_CANCELED")


def update_state(endpoint) -> str | None:
    """The endpoint's ``config_update`` state as text (the SDK gives an enum); None when there is no endpoint or state."""
    update = getattr(getattr(endpoint, "state", None), "config_update", None)
    return getattr(update, "value", update)


def deploy_action(desired: dict, served: dict | None, update: str | None = None, force: bool = False) -> str:
    """``update`` when any tag of the served model version differs, nothing is served, the last update failed or was
    cancelled (the endpoint keeps its old configuration and stays in that state until a new one is sent, so it is never
    ``unchanged``), or ``force`` is set; else ``unchanged``. ``force`` exists because the served pyfunc and its lookup
    definition live in the notebook ``08b``, which ``code_hash`` does not cover."""
    if force or served is None or update in FAILED_UPDATES:
        return "update"
    return "update" if any(served.get(tag) != desired[tag] for tag in VERSION_TAGS) else "unchanged"


def wait_while_updating(get, timeout: float, interval: float = 15, sleep=time.sleep, clock=time.monotonic):
    """The endpoint from ``get()`` (None when it does not exist), waiting only while an update is IN_PROGRESS.

    A failed or cancelled update is returned, not raised, so that the deploy can send a new configuration. The SDK's own
    waiter raises on those states, which would make every later run fail before it could repair the endpoint."""
    deadline = clock() + timeout
    while True:
        endpoint = get()
        if endpoint is None or update_state(endpoint) != "IN_PROGRESS":
            return endpoint
        if clock() >= deadline:
            raise DeployError(f"the endpoint is still updating after {int(timeout)} s")
        sleep(interval)


INVOKE_GROUP = "retail-hq"


def access_plan(scoring: str, table: str) -> dict:
    """What ``deploy`` grants (FR-016): ``CAN_QUERY`` on the endpoint for ``retail-hq`` and the scoring principal and for
    nobody else, and ``SELECT`` on the feature table for the scoring principal. Refuses a principal that could break out of
    the backticks of the GRANT."""
    if not scoring or not isinstance(scoring, str) or "`" in scoring:
        raise DeployError("scoring_service_principal must be the application id of a service principal")
    return {
        "endpoint": [{"group_name": INVOKE_GROUP, "permission_level": "CAN_QUERY"},
                     {"service_principal_name": scoring, "permission_level": "CAN_QUERY"}],
        "sql": f"GRANT SELECT ON TABLE {table} TO `{scoring}`",
    }


def probe_lookup(query, key: dict, attempts: int = 4, interval: float = 15, sleep=time.sleep) -> None:
    """One real call through the endpoint for a key of the published window.

    An endpoint can be Ready while its lookups fail: Model Serving grants the endpoint's own service principal SELECT on
    the online table when the endpoint is built, and an online table that was deleted and recreated is a new securable
    without that grant. Retries cover the cold start of a scaled-to-zero endpoint."""
    last = "no attempt"
    for attempt in range(attempts):
        try:
            if query(key):
                return
            last = "the endpoint returned no prediction"
        except Exception as error:  # the platform's error classes vary; the text is what the operator needs
            last = f"{type(error).__name__}: {error}"
        if attempt + 1 < attempts:
            sleep(interval)
    raise DeployError(f"the endpoint is Ready but a lookup for {key} fails ({last}). If the online table was deleted and "
                      "recreated, the endpoint lost its SELECT grant on it: start the refresh with force=true, so that a "
                      "new model version re-runs the permission setup")


def read_back_and_close(readback, close):
    """Runs ``readback``, then ``close`` (the revoke of PUBLIC's access to the Postgres schema and the check of what is left)
    whether or not the readback succeeded, so that a failed or timed-out readback never leaves the schema open. An error of
    ``close`` after a failed readback is logged and does not hide the readback error; after a good readback it is raised."""
    try:
        observed = readback()
    except BaseException:
        try:
            close()
        except Exception as error:
            LOG.warning("PUBLIC access to the online schema could not be closed after a failed readback: %s", error)
        raise
    close()
    return observed


def check_visible_rows(seen: int, built: int) -> None:
    """The publisher reads the row-filtered table, the build log holds the unfiltered count: a publisher that is no longer
    in ``retail-hq`` would see a subset, publish it and pass the readback, which compares filtered counts on both sides."""
    if int(seen) != int(built):
        raise ReadbackError(f"the publisher sees {seen} rows but the build wrote {built}: is it still a member of "
                            f"{INVOKE_GROUP}? (the row filter hides the rest)")


def check_deploy_identity(current_user: str, table_owner: str) -> None:
    if current_user.casefold() != table_owner.casefold():
        raise DeployError(f"deploy `serving/` as the identity that runs `retail_daily`: the feature table belongs to "
                          f"{table_owner}, and this run is {current_user}")


def served_version(endpoint, model_name: str) -> str | None:
    """The version of ``model_name`` in the endpoint's active configuration (a pending one is not served yet)."""
    config = getattr(endpoint, "config", None)
    for entity in (config and config.served_entities) or []:
        if entity.entity_name == model_name:
            return str(entity.entity_version)
    return None


def verify_served(endpoint, model_name: str, version: str) -> None:
    """Fail unless the last update finished and the endpoint serves ``version``. A failed update keeps the old one."""
    update = update_state(endpoint)
    served = served_version(endpoint, model_name)
    if update != "NOT_UPDATING" or served != str(version):
        raise DeployError(f"endpoint is not current: config_update {update}, serving version {served}, expected {version}")


# ---- publish readback ----

class ReadbackError(RuntimeError):
    pass


def check_readback(observed: dict, expected: dict) -> None:
    wrong = [f"{name}: online {observed.get(name)!r}, offline {value!r}"
             for name, value in expected.items() if observed.get(name) != value]
    if wrong:
        raise ReadbackError("the online copy differs from the feature table: " + "; ".join(wrong))


def read_until_published(read, expected: dict, timeout: float, interval: float = 20, sleep=time.sleep,
                         clock=time.monotonic) -> dict:
    """Read the online copy until it matches ``expected``. Publishing is asynchronous: the call returns before the copy
    is complete, and on the first run the online table does not exist yet, so a failed read is retried too."""
    deadline = clock() + timeout
    while True:
        try:
            observed = read()
            check_readback(observed, expected)
            return observed
        except Exception:
            if clock() >= deadline:
                raise
        sleep(interval)


# ---- the refresh task of retail_daily ----

REFRESH_TAG, REFRESH_ROLE = "retail_role", "serving_refresh"
REFRESH_WAIT = timedelta(seconds=3500)  # below the task's timeout of 3600 s, so the failure carries a message


class RefreshError(RuntimeError):
    pass


def trigger_serving_refresh(jobs, log=print, role: str = REFRESH_ROLE) -> str:
    """Start the job tagged ``retail_role=serving_refresh`` and wait for it; ``absent`` when ``serving/`` is not deployed.

    The job is found by tag because development mode prefixes job names. ``role`` differs only in the smoke test, so that
    its scratch job is never picked up by a daily run.
    """
    found = [job for job in jobs.list() if (job.settings.tags or {}).get(REFRESH_TAG) == role]
    if not found:
        log(f"no job is tagged {REFRESH_TAG}={role}: the serving bundle is not deployed, nothing to refresh")
        return "absent"
    if len(found) > 1:
        ids = ", ".join(str(job.job_id) for job in found)
        raise RefreshError(f"more than one job is tagged {REFRESH_TAG}={role} (job ids {ids}): keep one")
    job_id = found[0].job_id
    log(f"starting the serving refresh, job {job_id}")
    try:
        run = jobs.run_now(job_id=job_id).result(timeout=REFRESH_WAIT)
    except Exception as error:
        raise RefreshError(f"serving refresh job {job_id} failed or could not be started: {error}") from error
    result = getattr(run.state, "result_state", None)
    result = getattr(result, "value", result)
    if result != "SUCCESS":  # a FAILED or SKIPPED run ends the wait without raising
        raise RefreshError(f"serving refresh job {job_id} ended as {result}: {run.state.state_message} {run.run_page_url}")
    log(f"serving refresh succeeded: {run.run_page_url}")
    return "succeeded"
