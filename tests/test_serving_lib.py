"""F14: the served feature window, the request checks and the deploy helpers of ``serving_lib`` (pure pandas)."""
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from forecast_lib import (
    FEATURES,
    HORIZON,
    QUANTILES,
    TARGET,
    add_features,
    build_panel,
    enforce_interval,
    model_input,
    train_model,
)
from serving_lib import (
    CODE_FILES,
    FEATURE_COLUMNS,
    LOOKUP_FEATURES,
    DeployError,
    ReadbackError,
    RequestError,
    access_plan,
    check_deploy_identity,
    check_readback,
    check_visible_rows,
    code_hash,
    deploy_action,
    feature_window,
    probe_lookup,
    read_back_and_close,
    read_until_published,
    score,
    served_version,
    update_state,
    verify_served,
    wait_while_updating,
)

SRC = Path(__file__).resolve().parent.parent / "src"

BUILD_ID = "build-1"
HISTORY_DAYS = 90
FIRST_SALE = pd.Timestamp("2026-09-01")
LAST_SALE = FIRST_SALE + pd.Timedelta(days=HISTORY_DAYS - 1)
# S02 opens ten days before the last sale, so the window starts before it does
OPEN_DATE = LAST_SALE - pd.Timedelta(days=9)


@pytest.fixture(scope="module")
def features():
    stores = pd.DataFrame({
        "store_id": ["S01", "S02"], "region": ["AMBA", "Centro"], "store_format": ["mall", "street"],
        "open_date": [None, OPEN_DATE.date()],
    })
    products = pd.DataFrame({"product_id": ["P001", "P002"], "category": ["Drinks", "Snacks"]})
    days = pd.date_range(FIRST_SALE, LAST_SALE, freq="D")
    sales = pd.DataFrame(
        [(day, store, product, (i % 7) + s + p)
         for i, day in enumerate(days)
         for s, store in enumerate(stores["store_id"])
         for p, product in enumerate(products["product_id"])
         if store == "S01" or day >= OPEN_DATE],
        columns=["sale_date", "store_id", "product_id", "units_sold"],
    )
    promotions = pd.DataFrame({
        "product_id": ["P001"], "region": [None], "start_date": [LAST_SALE + pd.Timedelta(days=1)],
        "end_date": [LAST_SALE + pd.Timedelta(days=7)], "discount_pct": [0.2],
    })
    return add_features(build_panel(sales, stores, products, promotions))


@pytest.fixture(scope="module")
def window(features):
    return feature_window(features, LAST_SALE, BUILD_ID)


# ---- T007: the window ----

def test_window_has_the_56_dates_around_the_last_sale(window):
    dates = sorted(window["feature_date"].unique())
    assert len(dates) == 2 * HORIZON == 56
    assert dates[0] == str((LAST_SALE - pd.Timedelta(days=27)).date())
    assert dates[-1] == str((LAST_SALE + pd.Timedelta(days=28)).date())


def test_window_has_one_row_per_key_and_none_before_a_store_opens(window):
    assert not window.duplicated(["store_id", "product_id", "feature_date"]).any()
    assert (window.groupby(["store_id", "product_id"]).size().loc["S01"] == 56).all()
    assert window.loc[window["store_id"] == "S02", "feature_date"].min() == str(OPEN_DATE.date())


def test_window_values_are_those_of_the_training_features(features, window):
    source = features.assign(feature_date=features["sale_date"].dt.strftime("%Y-%m-%d"))
    merged = window.merge(source, on=["store_id", "product_id", "feature_date"], suffixes=("", "_source"))
    assert len(merged) == len(window)
    for name in FEATURES:
        if name not in ("store_id", "product_id"):
            pd.testing.assert_series_equal(merged[name], merged[f"{name}_source"], check_names=False, check_dtype=False)


def test_window_columns_are_the_table_columns(window):
    assert list(window.columns) == FEATURE_COLUMNS
    assert set(FEATURE_COLUMNS) == set(FEATURES) | {"feature_date", "last_sales_date", "build_id"}
    assert set(window["build_id"]) == {BUILD_ID}
    assert set(window["last_sales_date"]) == {LAST_SALE.date()}


def test_window_keys_are_text_and_missing_lags_stay_missing(window):
    assert window["feature_date"].map(type).eq(str).all()
    assert window["feature_date"].str.fullmatch(r"\d{4}-\d{2}-\d{2}").all()
    assert window["lag_364"].isna().all() and np.issubdtype(window["lag_364"].dtype, np.floating)


# ---- T009: scoring ----

@pytest.fixture(scope="module")
def models(features):
    known = features[features[TARGET].notna() & (features["sale_date"] >= FIRST_SALE + pd.Timedelta(days=30))]
    return tuple(train_model(known, quantile=q, max_iter=15, min_samples_leaf=5) for q in (None, *QUANTILES))


@pytest.fixture(scope="module")
def dates(window):
    return window["feature_date"].min(), window["feature_date"].max()


def looked_up(window):
    """What the feature lookup hands to the model: the three request fields, then the looked-up columns."""
    rows = window.rename(columns={"feature_date": "sale_date"})
    return rows[["store_id", "product_id", "sale_date", *LOOKUP_FEATURES]].reset_index(drop=True)


def run(frame, models, dates):
    return score(frame, *models, first_date=dates[0], last_date=dates[1])


def test_future_dates_equal_the_daily_forecast(features, window, models, dates):
    future = features[features[TARGET].isna()].copy()  # section 4 of 04_demand_forecast.py, step by step
    future_input = model_input(future)
    future["forecast_units"] = models[0].predict(future_input).round(1)
    future["p10"], future["p90"] = enforce_interval(
        future["forecast_units"], models[1].predict(future_input), models[2].predict(future_input))
    future["sale_date"] = future["sale_date"].dt.strftime("%Y-%m-%d")

    rows = looked_up(window[window["feature_date"] > str(LAST_SALE.date())])
    result = pd.concat([rows[["store_id", "product_id", "sale_date"]], run(rows, models, dates)], axis=1)
    merged = result.merge(future, on=["store_id", "product_id", "sale_date"], suffixes=("", "_daily"))

    assert len(merged) == len(rows) > 0
    for name in ("forecast_units", "p10", "p90"):
        np.testing.assert_array_equal(merged[name].to_numpy(), merged[f"{name}_daily"].to_numpy())


def test_past_dates_keep_the_interval_around_the_forecast(window, models, dates):
    result = run(looked_up(window[window["feature_date"] <= str(LAST_SALE.date())]), models, dates)
    assert list(result.columns) == ["forecast_units", "p10", "p90"]
    assert ((0 <= result["p10"]) & (result["p10"] <= result["forecast_units"])
            & (result["forecast_units"] <= result["p90"])).all()


@pytest.fixture
def one(window):
    return looked_up(window).iloc[[-1]].reset_index(drop=True)


def missing_row(sale_date):
    """A key with no online row: every looked-up column is empty."""
    return pd.DataFrame([{"store_id": "S99", "product_id": "P001", "sale_date": sale_date,
                          **{name: None for name in LOOKUP_FEATURES}}])


@pytest.mark.parametrize("field", ["store_id", "product_id", "sale_date"])
def test_missing_field_is_named(one, models, dates, field):
    for frame in (one.drop(columns=[field]), one.assign(**{field: None})):
        with pytest.raises(RequestError, match=f"missing field: {field}"):
            run(frame, models, dates)


@pytest.mark.parametrize("value", ["2026/12/01", "01-12-2026", "2026-13-01", "2026-12-1", "tomorrow", 20261201])
def test_bad_date(one, models, dates, value):
    with pytest.raises(RequestError, match="^sale_date must be YYYY-MM-DD"):
        run(one.assign(sale_date=value), models, dates)


def test_both_window_edges(one, models, dates):
    first, last = pd.Timestamp(dates[0]), pd.Timestamp(dates[1])
    for edge in (first, last):
        assert len(run(one.assign(sale_date=str(edge.date())), models, dates)) == 1
    for outside in (first - pd.Timedelta(days=1), last + pd.Timedelta(days=1)):
        with pytest.raises(RequestError, match=f"^feature date out of horizon.*{dates[0]} to {dates[1]}"):
            run(one.assign(sale_date=str(outside.date())), models, dates)


def test_missing_row_returns_no_number(models, dates):
    with pytest.raises(RequestError, match="^no features for store_id, product_id, sale_date"):
        run(missing_row(dates[1]), models, dates)


def test_missing_feature_column(one, models, dates):
    with pytest.raises(RequestError, match="^feature schema differs from training.*lag_28"):
        run(one.drop(columns=["lag_28"]), models, dates)
    with pytest.raises(RequestError, match="^feature schema differs from training.*category"):
        run(one.drop(columns=["category"]), models, dates)


def test_checks_run_in_order(one, models, dates):
    outside_and_missing = missing_row("2031-01-01").drop(columns=["lag_28"])
    with pytest.raises(RequestError, match="^sale_date must be"):
        run(outside_and_missing.assign(sale_date="x"), models, dates)
    with pytest.raises(RequestError, match="^feature date out of horizon"):
        run(outside_and_missing, models, dates)
    with pytest.raises(RequestError, match="^no features for"):
        run(outside_and_missing.assign(sale_date=dates[1]), models, dates)


def test_one_bad_record_fails_the_whole_request(one, models, dates):
    batch = pd.concat([one, missing_row(dates[1])], ignore_index=True)
    with pytest.raises(RequestError, match="^no features for.*S99"):
        run(batch, models, dates)


def test_missing_lags_alone_are_accepted(one, models, dates):
    nulls = {name: None for name in LOOKUP_FEATURES if name.startswith(("lag_", "mean_"))}
    assert len(run(one.assign(**nulls), models, dates)) == 1


# ---- T010: deploy helpers ----

TAGS = {"point_version": "3", "p10_version": "3", "p90_version": "3", "first_date": "2026-11-01",
        "last_date": "2026-12-26", "code_hash": "abc"}


def test_an_endpoint_that_matches_is_left_alone():
    assert deploy_action(TAGS, {**TAGS, "other": "x"}) == "unchanged"


@pytest.mark.parametrize("tag", list(TAGS))
def test_each_tag_alone_forces_an_update(tag):
    assert deploy_action(TAGS, {**TAGS, tag: "different"}) == "update"
    assert deploy_action(TAGS, {k: v for k, v in TAGS.items() if k != tag}) == "update"


def test_no_served_version_forces_an_update():
    assert deploy_action(TAGS, None) == "update"


def test_force_updates_even_when_nothing_differs():
    # the served pyfunc lives in the notebook 08b, which code_hash does not cover
    assert deploy_action(TAGS, dict(TAGS), "NOT_UPDATING", force=True) == "update"
    assert deploy_action(TAGS, dict(TAGS), "NOT_UPDATING", force=False) == "unchanged"


def test_the_endpoint_is_open_to_retail_hq_and_the_scoring_principal_only():
    plan = access_plan("22222222-bbbb", "c.s.pos_forecast_features")
    assert plan["endpoint"] == [
        {"group_name": "retail-hq", "permission_level": "CAN_QUERY"},
        {"service_principal_name": "22222222-bbbb", "permission_level": "CAN_QUERY"},
    ]


def test_the_scoring_principal_gets_select_on_the_feature_table_and_nothing_wider():
    sql = access_plan("22222222-bbbb", "c.s.pos_forecast_features")["sql"]
    assert sql == "GRANT SELECT ON TABLE c.s.pos_forecast_features TO `22222222-bbbb`"


@pytest.mark.parametrize("scoring", ["", None, "x`; DROP TABLE t; --", "a`b"])
def test_a_scoring_principal_that_is_empty_or_could_break_the_grant_is_refused(scoring):
    with pytest.raises(DeployError, match="application id of a service principal"):
        access_plan(scoring, "c.s.t")


KEY = {"store_id": "S01", "product_id": "P001", "sale_date": "2026-11-01"}


def test_the_schema_is_closed_after_a_good_readback_and_a_failure_to_close_is_raised():
    calls = []
    observed = read_back_and_close(lambda: calls.append("read") or {"row_count": 1}, lambda: calls.append("close"))
    assert observed == {"row_count": 1}
    assert calls == ["read", "close"]

    def cannot_close():
        raise RuntimeError("PUBLIC can still use Postgres schema feature_store")

    with pytest.raises(RuntimeError, match="PUBLIC can still use"):
        read_back_and_close(lambda: {}, cannot_close)


def test_the_schema_is_closed_even_when_the_readback_fails_and_its_error_is_kept():
    closed = []

    def readback():
        raise ReadbackError("the online copy differs")

    with pytest.raises(ReadbackError, match="differs"):
        read_back_and_close(readback, lambda: closed.append(True))
    assert closed == [True]


def test_a_failure_to_close_after_a_failed_readback_does_not_hide_the_readback_error():
    def readback():
        raise ReadbackError("timed out waiting for the online copy")

    def cannot_close():
        raise RuntimeError("schema does not exist yet")

    with pytest.raises(ReadbackError, match="timed out"):
        read_back_and_close(readback, cannot_close)


def test_a_lookup_that_answers_passes_at_once():
    waited = []
    probe_lookup(lambda key: [{"forecast_units": 1.0}], KEY, sleep=waited.append)
    assert waited == []


def test_a_cold_endpoint_is_retried_until_it_answers():
    answers = iter([RuntimeError("starting"), RuntimeError("starting"), [{"forecast_units": 1.0}]])

    def query(key):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    waited = []
    probe_lookup(query, KEY, interval=15, sleep=waited.append)
    assert waited == [15, 15]


@pytest.mark.parametrize("failing", [RuntimeError("no features for store_id, product_id, sale_date"), None])
def test_a_ready_endpoint_whose_lookups_fail_names_the_remedy(failing):
    # an online table that was recreated is a new securable: the endpoint lost its SELECT grant but still shows Ready
    def query(key):
        if failing:
            raise failing
        return []

    with pytest.raises(DeployError, match="Ready but a lookup.*force=true"):
        probe_lookup(query, KEY, attempts=3, sleep=lambda seconds: None)


def test_the_last_error_is_in_the_message():
    with pytest.raises(DeployError, match="PERMISSION_DENIED"):
        probe_lookup(lambda key: (_ for _ in ()).throw(RuntimeError("PERMISSION_DENIED on online table")), KEY,
                     attempts=2, sleep=lambda seconds: None)


def test_a_publisher_that_sees_fewer_rows_than_the_build_wrote_is_refused():
    check_visible_rows(112, 112)
    with pytest.raises(ReadbackError, match="sees 40 rows but the build wrote 112.*retail-hq"):
        check_visible_rows(40, 112)


@pytest.mark.parametrize("failed", ["UPDATE_FAILED", "UPDATE_CANCELED"])
def test_a_failed_or_cancelled_update_is_repaired_even_when_the_tags_match(failed):
    # the endpoint keeps its old configuration and stays in that state until a new one is sent
    assert deploy_action(TAGS, dict(TAGS), failed) == "update"


@pytest.mark.parametrize("state", [None, "NOT_UPDATING", "IN_PROGRESS"])
def test_other_states_do_not_force_an_update(state):
    assert deploy_action(TAGS, dict(TAGS), state) == "unchanged"


@pytest.mark.parametrize("changed", CODE_FILES)
def test_a_change_in_any_code_file_changes_the_hash(tmp_path, changed):
    for name in CODE_FILES:
        (tmp_path / name).write_text((SRC / name).read_text())
    before = code_hash(tmp_path)
    assert before == code_hash(SRC)
    (tmp_path / changed).write_text((tmp_path / changed).read_text() + "# changed\n")
    assert code_hash(tmp_path) != before
    assert set(CODE_FILES) == {"serving_lib.py", "forecast_lib.py", "calendar_constants.py"}


def test_only_the_owner_of_the_feature_table_may_deploy():
    check_deploy_identity("Owner@example.com", "owner@example.com")
    with pytest.raises(DeployError, match="deploy `serving/` as the identity that runs `retail_daily`"):
        check_deploy_identity("other@example.com", "owner@example.com")


def endpoint(version="4", update="NOT_UPDATING", name="c.s.demand_forecast_serving"):
    entity = SimpleNamespace(entity_name=name, entity_version=version)
    return SimpleNamespace(config=SimpleNamespace(served_entities=[entity]), state=SimpleNamespace(config_update=update))


def test_the_served_version_comes_from_the_active_config():
    assert served_version(endpoint(), "c.s.demand_forecast_serving") == "4"
    assert served_version(endpoint(), "c.s.other") is None
    assert served_version(SimpleNamespace(config=None), "c.s.demand_forecast_serving") is None


def test_the_update_state_is_text_whether_the_sdk_gives_an_enum_or_a_string():
    assert update_state(endpoint(update=SimpleNamespace(value="UPDATE_FAILED"))) == "UPDATE_FAILED"
    assert update_state(endpoint(update="NOT_UPDATING")) == "NOT_UPDATING"
    assert update_state(SimpleNamespace(state=None)) is None
    assert update_state(None) is None


class UpdateClock:
    def __init__(self):
        self.now, self.slept = 0.0, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def test_a_failed_update_is_returned_not_raised():
    failed = endpoint(update="UPDATE_FAILED")
    clock = UpdateClock()
    assert wait_while_updating(lambda: failed, 600, sleep=clock.sleep, clock=clock) is failed
    assert clock.slept == []


def test_a_missing_endpoint_is_none():
    assert wait_while_updating(lambda: None, 600) is None


def test_it_waits_while_an_update_is_in_progress_and_then_returns_the_endpoint():
    states = iter(["IN_PROGRESS", "IN_PROGRESS", "NOT_UPDATING"])
    clock = UpdateClock()
    done = wait_while_updating(lambda: endpoint(update=next(states)), 600, interval=15, sleep=clock.sleep, clock=clock)
    assert update_state(done) == "NOT_UPDATING"
    assert clock.slept == [15, 15]


def test_an_update_that_never_finishes_times_out():
    clock = UpdateClock()
    with pytest.raises(DeployError, match="still updating after 60 s"):
        wait_while_updating(lambda: endpoint(update="IN_PROGRESS"), 60, interval=15, sleep=clock.sleep, clock=clock)


def test_only_a_finished_update_to_the_expected_version_is_verified():
    verify_served(endpoint(), "c.s.demand_forecast_serving", "4")
    for broken in (endpoint(update="UPDATE_FAILED"), endpoint(update="IN_PROGRESS"), endpoint(version="3")):
        with pytest.raises(DeployError, match="not current"):
            verify_served(broken, "c.s.demand_forecast_serving", "4")


EXPECTED = {"row_count": 112, "first_feature_date": "2026-11-01", "last_feature_date": "2026-12-26",
            "last_sales_date": "2026-11-28", "build_id": BUILD_ID}


def test_a_matching_readback_passes():
    check_readback(dict(EXPECTED), EXPECTED)


@pytest.mark.parametrize("field", list(EXPECTED))
def test_readback_rejects_each_wrong_value(field):
    with pytest.raises(ReadbackError, match=field):
        check_readback({**EXPECTED, field: None}, EXPECTED)


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def test_the_readback_waits_for_the_publish_to_finish():
    clock, answers = Clock(), [RuntimeError("relation does not exist"), {**EXPECTED, "row_count": 0}, EXPECTED]

    def read():
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert read_until_published(read, EXPECTED, timeout=60, interval=10, sleep=clock.sleep, clock=clock) == EXPECTED
    assert clock.now == 20


def test_the_readback_gives_up_after_the_timeout():
    clock = Clock()
    with pytest.raises(ReadbackError, match="row_count"):
        read_until_published(lambda: {**EXPECTED, "row_count": 0}, EXPECTED, timeout=30, interval=10,
                             sleep=clock.sleep, clock=clock)
    assert clock.now == 30
