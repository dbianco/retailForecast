"""F7b: the bundle variables and job graph of the access mode, the value check, and the warning in the documents.

Condition tasks, ``run_if`` and the grants themselves only run in a workspace (``specs/016-open-access-mode/gates.md``).
"""
import re
from pathlib import Path

import duckdb
import pytest
import yaml
from sql_harness import split_notebook_statements

ROOT = Path(__file__).resolve().parent.parent
CHECK_SQL = ROOT / "src" / "05_access_mode_check.sql"
CONTRACT = ROOT / "specs" / "016-open-access-mode" / "contracts" / "access-modes.md"
GROUPS = ["retail-hq"] + [f"retail-region-{r}" for r in ("amba", "centro", "cuyo", "noa", "patagonia", "costa")]
NEW_TASKS = ["access_mode_check", "access_is_open", "access_functions_open", "access_is_open_apply", "apply_access_open"]
MESSAGE = "access_mode must be 'enforced' or 'open'"
WARNING = ["no regional access control", "demos and tutorials only", "every table is readable by every workspace user"]


def bundle():
    return yaml.safe_load((ROOT / "databricks.yml").read_text())


def tasks():
    return {t["task_key"]: t for t in bundle()["resources"]["jobs"]["retail_daily"]["tasks"]}


def depends(task_key):
    return {(d["task_key"], d.get("outcome")) for d in tasks()[task_key].get("depends_on", [])}


def test_the_access_mode_variable_defaults_to_enforced():
    assert bundle()["variables"]["access_mode"]["default"] == "enforced"


@pytest.mark.parametrize("task_key, expected", [
    ("access_mode_check", {("setup_schema", None)}),
    ("access_is_open", {("access_mode_check", None)}),
    ("access_functions", {("access_is_open", "false")}),
    ("access_functions_open", {("access_is_open", "true")}),
    ("seed_data", {("access_functions", None), ("access_functions_open", None)}),
    ("seed_odoo", {("access_functions", None), ("access_functions_open", None)}),
    ("access_is_open_apply", {("stock_cover", None), ("metric_view", None)}),
    ("apply_access", {("access_is_open_apply", "false")}),
    ("apply_access_open", {("access_is_open_apply", "true")}),
    ("build_feature_table", {("apply_access", None), ("apply_access_open", None)}),
    ("crm_ai_setup", {("apply_access", None), ("apply_access_open", None)}),
    ("access_is_open_crm_ai", {("crm_ai_setup", None)}),
    ("crm_ai_grants", {("access_is_open_crm_ai", "false")}),
    ("crm_ai_grants_open", {("access_is_open_crm_ai", "true")}),
    ("crm_ai", {("crm_ai_setup", None)}),
])
def test_task_dependencies(task_key, expected):
    assert depends(task_key) == expected


def test_only_the_joins_run_after_an_excluded_branch():
    joined = {key for key, task in tasks().items() if task.get("run_if") == "AT_LEAST_ONE_SUCCESS"}
    assert joined == {"seed_data", "seed_odoo", "build_feature_table", "crm_ai_setup"}
    assert all("run_if" not in task for key, task in tasks().items() if key not in joined)


@pytest.mark.parametrize("task_key", ["access_is_open", "access_is_open_apply"])
def test_the_condition_tasks_compare_the_variable_with_open(task_key):
    assert tasks()[task_key]["condition_task"] == {"op": "EQUAL_TO", "left": "${var.access_mode}", "right": "open"}


def test_notebook_paths_and_the_check_parameter():
    found = tasks()
    assert found["access_mode_check"]["notebook_task"] == {
        "notebook_path": "./src/05_access_mode_check.sql", "base_parameters": {"access_mode": "${var.access_mode}"}}
    assert found["access_functions"]["notebook_task"]["notebook_path"] == "./src/05_access_control.sql"
    assert found["access_functions_open"]["notebook_task"]["notebook_path"] == "./src/05_access_control_open.sql"
    assert found["apply_access"]["notebook_task"]["notebook_path"] == "./src/05c_apply_access.sql"
    assert found["apply_access_open"]["notebook_task"]["notebook_path"] == "./src/05c_apply_access_open.sql"


def test_the_new_tasks_name_no_group():
    assert "retail-" not in yaml.safe_dump([tasks()[key] for key in NEW_TASKS])


def test_the_dashboard_readers_default_to_the_seven_groups():
    variable = bundle()["variables"]["dashboard_readers"]
    assert variable["type"] == "complex"
    assert variable["default"] == [{"level": "CAN_READ", "group_name": group} for group in GROUPS]


def test_the_open_target_sets_both_values_and_shares_the_state_of_dev():
    """A complex variable cannot be set from the command line, so the target carries both values (CLI 1.32)."""
    targets = bundle()["targets"]
    assert "access_mode" not in targets["dev"].get("variables", {})
    opened = targets["open"]
    assert opened["variables"]["access_mode"] == "open"
    assert opened["variables"]["dashboard_readers"] == [{"level": "CAN_READ", "group_name": "users"}]
    assert opened["mode"] == "development"
    assert opened["workspace"]["root_path"].endswith("/.bundle/${bundle.name}/dev")  # the state path of dev: same resources


# ---- the value check ----

def check(value):
    (statement,) = split_notebook_statements(CHECK_SQL)
    assert ":access_mode" in statement
    db = duckdb.connect(":memory:")
    db.execute("CREATE MACRO assert_true(c, message) AS CASE WHEN c THEN NULL ELSE error(message) END")
    db.execute(statement.replace(":access_mode", "$access_mode"), {"access_mode": value}).fetchall()


@pytest.mark.parametrize("value", ["enforced", "open"])
def test_a_valid_access_mode_passes(value):
    check(value)


@pytest.mark.parametrize("value", ["Open", "OPEN", "", " open", "none", None])
def test_an_invalid_access_mode_stops_the_run(value):
    with pytest.raises(duckdb.Error) as error:
        check(value)
    assert str(error.value).endswith(MESSAGE)


# ---- the warning (FR-010) ----

def plain(text):
    return " ".join(text.replace("**", "").replace("`", "").split())


def readme_section():
    match = re.search(r"^### Open access mode$(.*?)(?=^#{2,3} )", (ROOT / "README.md").read_text(), flags=re.M | re.S)
    assert match, "README has no 'Open access mode' subsection"
    return match.group(1)


def claude_bullet():
    lines = (ROOT / "CLAUDE.md").read_text().splitlines()
    (bullet,) = [line for line in lines if line.startswith("- **Region-based access (F7):**")]
    return bullet


@pytest.mark.parametrize("phrase", WARNING)
def test_the_contract_states_the_warning(phrase):
    assert phrase in plain(CONTRACT.read_text())


@pytest.mark.parametrize("read", [readme_section, claude_bullet])
@pytest.mark.parametrize("phrase", WARNING)
def test_the_documents_carry_the_warning(read, phrase):
    assert phrase in plain(read())
