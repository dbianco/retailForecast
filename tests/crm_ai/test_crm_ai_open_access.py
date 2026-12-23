"""F16 in the two access modes of F7b: the grant notebooks and the fill guard."""
import re

import pytest
from sql_harness import ACCESS_SQL, ROOT, filtered_rows, load_access_functions, set_groups, split_notebook_statements
from stubs import build_crm_ai_db, duckdb_query

import crm_ai_lib as lib

ENFORCED = ROOT / "src" / "09c_crm_ai_grants.sql"
OPEN = ROOT / "src" / "09c_crm_ai_grants_open.sql"
OPEN_FUNCTIONS = ROOT / "src" / "05_access_control_open.sql"
GRANT = re.compile(r"GRANT SELECT ON (?:TABLE|VIEW) workspace\.retail_demo\.(\w+) TO `([^`]+)`$")
CACHES = ["gold_opportunity_sentiment_cache", "gold_weekly_at_risk_digest_cache"]


def grants(path):
    found = []
    for statement in split_notebook_statements(path):
        match = GRANT.match(statement)
        assert match, f"{path.name}: only GRANT SELECT is allowed, not {statement}"
        found.append(match.groups())
    return found


def shared_cells(path):
    cells = path.read_text().split("-- COMMAND ----------")
    return [c for c in cells[1:] if "-- SWAPPED" not in c]


def test_both_files_grant_the_same_objects():
    assert {o for o, _ in grants(ENFORCED)} == {o for o, _ in grants(OPEN)} == {
        "gold_opportunity_sentiment", "gold_weekly_at_risk_digest", "crm_ai_run_log"}


def test_the_open_file_grants_to_account_users_only_and_warns():
    assert {principal for _, principal in grants(OPEN)} == {"account users"}
    assert "retail-" not in OPEN.read_text()
    assert "no regional access control" in OPEN.read_text().split("-- COMMAND ----------")[0]


def test_the_cells_outside_the_header_and_swapped_are_identical():
    assert shared_cells(ENFORCED) == shared_cells(OPEN)


@pytest.mark.parametrize("path", [ENFORCED, OPEN])
def test_internal_objects_are_never_granted(path):
    granted = {o for o, _ in grants(path)}
    assert not granted & {*CACHES, "v_crm_sentiment_input", "v_crm_digest_input", "crm_ai_settings"}


def cache_db(functions, groups):
    con = build_crm_ai_db()
    load_access_functions(con, groups=groups, path=functions)
    for table in CACHES:
        con.execute(f"INSERT INTO {table} (region) VALUES ('Centro'), ('AMBA'), (NULL)")
    return con


def test_open_mode_a_user_in_no_group_passes_the_guard_and_sees_every_row():
    con = cache_db(OPEN_FUNCTIONS, ())
    lib.require_all_regions(duckdb_query(con))
    assert all(len(filtered_rows(con, table)) == 3 for table in CACHES)


@pytest.mark.parametrize("groups", [(), ("retail-region-centro",)])
def test_enforced_mode_the_guard_stops_everyone_but_hq(groups):
    con = cache_db(ACCESS_SQL, groups)
    with pytest.raises(PermissionError):
        lib.require_all_regions(duckdb_query(con))
    set_groups(con, ("retail-hq",))
    lib.require_all_regions(duckdb_query(con))
    assert all(len(filtered_rows(con, table)) == 3 for table in CACHES)
