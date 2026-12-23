"""F15: the widget checks of scripts/f15_smoke_test.py (the notebook cannot be imported: it needs dbutils and a workspace)."""
import ast
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "f15_smoke_test.py"


def load_check():
    tree = ast.parse(SCRIPT.read_text())
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "check_settings")
    namespace = {}
    exec(compile(ast.Module([function], []), str(SCRIPT), "exec"), namespace)
    return namespace["check_settings"]


GOOD = dict(catalog="workspace", schema="retail_demo", endpoint="smoke-f15", embedding="databricks-gte-large-en",
            non_admin="someone@example.com", keep_v4="true", phase="all")


def test_the_defaults_and_a_named_user_pass():
    check = load_check()
    check(**GOOD)
    check(**{**GOOD, "non_admin": ""})


@pytest.mark.parametrize("field, value", [
    ("catalog", "workspace; DROP TABLE x"), ("schema", "retail-demo"), ("schema", "a.b"),
    ("endpoint", "retail-demo-vs"), ("endpoint", "smoke-f15; x"), ("endpoint", "_smoke_f15"),
    ("embedding", "x' OR '1'='1"), ("non_admin", "a`; DROP"), ("keep_v4", "yes"), ("phase", "everything"),
])
def test_unacceptable_values_are_refused(field, value):
    with pytest.raises(ValueError):
        load_check()(**{**GOOD, field: value})


def test_only_an_endpoint_this_run_created_is_deleted_unless_it_is_the_cleanup_phase():
    text = SCRIPT.read_text()
    assert "ENDPOINT_CREATED or PHASE == \"cleanup\"" in text
    assert "already exists: this notebook only creates and deletes its own" in text
