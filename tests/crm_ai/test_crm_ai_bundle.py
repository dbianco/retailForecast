"""F16: the five job tasks, and that nothing else depends on them (FR-016)."""
import pytest
import yaml
from sql_harness import APPLY_ACCESS_SQL, ROOT

F16 = ["crm_ai_setup", "access_is_open_crm_ai", "crm_ai_grants", "crm_ai_grants_open", "crm_ai"]


def job():
    return yaml.safe_load((ROOT / "databricks.yml").read_text())["resources"]["jobs"]["retail_daily"]


def tasks():
    return {t["task_key"]: t for t in job()["tasks"]}


def depends(key):
    return {(d["task_key"], d.get("outcome")) for d in tasks()[key].get("depends_on", [])}


@pytest.mark.parametrize("key, expected", [
    ("crm_ai_setup", {("apply_access", None), ("apply_access_open", None)}),
    ("access_is_open_crm_ai", {("crm_ai_setup", None)}),
    ("crm_ai_grants", {("access_is_open_crm_ai", "false")}),
    ("crm_ai_grants_open", {("access_is_open_crm_ai", "true")}),
    ("crm_ai", {("crm_ai_setup", None)}),
])
def test_dependencies(key, expected):
    assert depends(key) == expected


def test_paths_condition_and_run_if():
    found = tasks()
    assert {k: found[k]["notebook_task"] for k in F16 if "notebook_task" in found[k]} == {
        "crm_ai_setup": {"notebook_path": "./src/09_crm_ai_setup.sql"},
        "crm_ai_grants": {"notebook_path": "./src/09c_crm_ai_grants.sql"},
        "crm_ai_grants_open": {"notebook_path": "./src/09c_crm_ai_grants_open.sql"},
        "crm_ai": {"notebook_path": "./src/09b_crm_ai_fill.py"},
    }
    assert found["access_is_open_crm_ai"]["condition_task"] == {
        "op": "EQUAL_TO", "left": "${var.access_mode}", "right": "open"}
    assert found["crm_ai_setup"]["run_if"] == "AT_LEAST_ONE_SUCCESS"
    assert job()["schedule"]["pause_status"] == "PAUSED"


def test_no_other_task_depends_on_an_f16_task():
    for key, task in tasks().items():
        if key not in F16:
            assert not {d["task_key"] for d in task.get("depends_on", [])} & set(F16), key


def test_the_enforced_grant_notebooks_name_no_f16_object():
    for path in (APPLY_ACCESS_SQL, ROOT / "src" / "05c_apply_access_open.sql"):
        text = path.read_text()
        for name in ("crm_ai", "gold_opportunity_sentiment", "gold_weekly_at_risk_digest"):
            assert name not in text, f"{path.name}: {name}"


def test_no_f16_task_names_a_group():
    assert "retail-" not in yaml.safe_dump([tasks()[key] for key in F16])
