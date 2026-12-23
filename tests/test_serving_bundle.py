"""F14: the two bundles agree with each other and with the code that reads them (no workspace needed)."""
from pathlib import Path

import yaml

from serving_lib import REFRESH_ROLE, REFRESH_TAG, REFRESH_WAIT

ROOT = Path(__file__).resolve().parent.parent


def load(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text())


def serving_jobs() -> dict:
    return load("serving/databricks.yml")["resources"]["jobs"]


def test_the_tag_of_the_serving_job_is_the_one_the_trigger_looks_for():
    # a drift here makes refresh_serving find no job and let retail_daily succeed without ever publishing
    assert serving_jobs()["retail_serving_refresh"]["tags"] == {REFRESH_TAG: REFRESH_ROLE}


def test_only_the_publish_job_runs_as_the_publisher():
    jobs = serving_jobs()
    assert jobs["retail_publish_features"]["run_as"] == {"service_principal_name": "${var.publisher_service_principal}"}
    # the deploy step must run as the identity that owns the feature table and the champions (research R9)
    assert "run_as" not in jobs["retail_serving_refresh"]


def test_the_two_principals_have_no_default_so_a_missing_one_stops_the_deploy():
    variables = load("serving/databricks.yml")["variables"]
    for name in ("publisher_service_principal", "scoring_service_principal"):
        assert "default" not in variables[name]


def test_the_time_budgets_nest():
    jobs = serving_jobs()
    daily = load("databricks.yml")["resources"]["jobs"]["retail_daily"]["tasks"]
    caller = next(task for task in daily if task["task_key"] == "refresh_serving")["timeout_seconds"]
    refresh = jobs["retail_serving_refresh"]["timeout_seconds"]
    publish = next(task for task in jobs["retail_publish_features"]["tasks"] if task["task_key"] == "publish")["timeout_seconds"]
    # publish, then the deploy, inside the serving job; the trigger waits less than its own task, so a timeout has a message
    assert publish < refresh < REFRESH_WAIT.total_seconds() < caller
