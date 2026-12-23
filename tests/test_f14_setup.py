"""F14: the one-time admin setup, with a fake workspace client."""
from types import SimpleNamespace

import pytest

from f14_setup import main

PUBLISHER, SCORING = "11111111-aaaa", "22222222-bbbb"
FEATURE_TABLE = "workspace.retail_demo.pos_forecast_features"
BUILD_LOG = "workspace.retail_demo.feature_build_log"
PUBLISH_LOG = "workspace.retail_demo.feature_publish_log"


class Workspace:
    def __init__(self, table_exists=True, authenticated=True, schema_exists=False):
        self.table_exists, self.authenticated = table_exists, authenticated
        self.grants_made, self.schemas_made, self.roles_made = [], [], []
        self.current_user = SimpleNamespace(me=self._me)
        self.tables = SimpleNamespace(exists=lambda full_name: SimpleNamespace(table_exists=self.table_exists))
        self.schemas = SimpleNamespace(create=self._create_schema)
        self.schema_exists = schema_exists

    def _me(self):
        if not self.authenticated:
            raise RuntimeError("token expired")
        return SimpleNamespace(user_name="admin@example.com")

    def _create_schema(self, name, catalog_name):
        if self.schema_exists:
            raise AlreadyExists()
        self.schemas_made.append(f"{catalog_name}.{name}")


class AlreadyExists(Exception):
    error_code = "SCHEMA_ALREADY_EXISTS"


class Actions:
    """The SDK calls of the script, recorded on the fake workspace."""

    def __init__(self, workspace):
        self.w = workspace

    def grant(self, securable_type, full_name, principal, privileges):
        self.w.grants_made.append((securable_type, full_name, principal, tuple(privileges)))

    def create_publisher_role(self, project, principal):
        self.w.roles_made.append((project, principal))


def run(phase, workspace=None, profile="retail", extra=()):
    workspace = workspace or Workspace()
    argv = ["--profile", profile, "--phase", phase, "--publisher-principal", PUBLISHER, "--scoring-principal", SCORING,
            *extra]
    printed = []
    code = main(argv, connect=lambda name: (workspace, Actions(workspace)), out=printed.append)
    return code, workspace, "\n".join(printed)


@pytest.mark.parametrize("profile", ["DEFAULT", "default", "", " "])
def test_the_default_or_an_empty_profile_is_refused(profile):
    code, workspace, _ = run("pre", profile=profile)
    assert code == 2 and not workspace.grants_made and not workspace.roles_made


def test_a_missing_profile_exits_2():
    with pytest.raises(SystemExit) as error:
        main(["--phase", "pre", "--publisher-principal", PUBLISHER, "--scoring-principal", SCORING],
             connect=lambda name: pytest.fail("must not connect"))
    assert error.value.code == 2


def test_rejected_credentials_exit_2():
    code, workspace, printed = run("pre", Workspace(authenticated=False))
    assert code == 2 and "token expired" in printed and not workspace.grants_made


def test_pre_creates_the_schema_and_role_and_grants_nothing_on_the_tables():
    code, workspace, printed = run("pre", Workspace(table_exists=False))
    assert code == 0
    assert workspace.schemas_made == ["workspace.feature_store"]
    assert workspace.roles_made == [("retail-demo", PUBLISHER)]
    assert not [g for g in workspace.grants_made if g[0] == "table"]
    # retail_demo is created by the first retail_daily: pre must work on a fresh workspace without it
    assert not [g for g in workspace.grants_made if g[1] == "workspace.retail_demo"]
    assert ("schema", "workspace.feature_store", PUBLISHER, ("USE_SCHEMA", "CREATE_TABLE")) in workspace.grants_made
    assert {g[2] for g in workspace.grants_made} == {PUBLISHER}
    assert "not verified (gate S6)" in printed


def test_pre_can_run_again():
    code, _, _ = run("pre", Workspace(schema_exists=True))
    assert code == 0


def test_post_needs_the_feature_table():
    code, workspace, printed = run("post", Workspace(table_exists=False))
    assert code == 1 and not workspace.grants_made
    assert "retail_daily" in printed


def test_post_grants_the_publisher_the_table_rights_and_no_other_write():
    code, workspace, _ = run("post")
    assert code == 0
    assert sorted(workspace.grants_made) == sorted([
        ("schema", "workspace.retail_demo", PUBLISHER, ("USE_SCHEMA",)),
        ("table", FEATURE_TABLE, PUBLISHER, ("SELECT",)),
        ("table", BUILD_LOG, PUBLISHER, ("SELECT",)),
        ("table", PUBLISH_LOG, PUBLISHER, ("SELECT", "MODIFY")),
    ])
    assert not workspace.schemas_made and not workspace.roles_made


def test_a_failed_grant_exits_1(monkeypatch):
    def fail(*args):
        raise RuntimeError("permission denied")

    monkeypatch.setattr(Actions, "grant", fail)
    code, _, printed = run("post")
    assert code == 1 and "permission denied" in printed
