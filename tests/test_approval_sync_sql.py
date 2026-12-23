"""Copy of approved lines (F9), run in DuckDB. DuckDB has no ``SHOW SCHEMAS IN``, so the two SHOW statements are answered from
its catalog; Databricks behaviour (the registered catalog, its metadata cache, the row-filtered target) is not checked here."""
import re

import duckdb
import pytest
from sql_harness import APPLY_ACCESS_SQL, adapt, load_access_functions, set_groups, split_notebook_statements

import approval_sync_lib as lib

TARGET = "workspace.retail_demo.gold_forecast_approved"
SOURCE = "retail_review.forecast_review.approved_line"


def database(source=True, review_catalog=True):
    db = duckdb.connect(":memory:")
    db.execute("ATTACH ':memory:' AS workspace")
    db.execute("CREATE SCHEMA workspace.retail_demo")
    load_access_functions(db)
    create = next(s for s in split_notebook_statements(APPLY_ACCESS_SQL) if s.startswith("CREATE TABLE"))
    db.execute(adapt(create))  # the target exactly as 05c creates it
    if review_catalog:
        db.execute("ATTACH ':memory:' AS retail_review")
    if source:
        db.execute("CREATE SCHEMA retail_review.forecast_review")
        db.execute(f"CREATE TABLE {SOURCE} AS SELECT {', '.join(lib.SOURCE_COLUMNS)} FROM {TARGET}")
    return db


def approve(db, store_id="S04", category="Bebidas", value=130):
    db.execute(f"INSERT INTO {SOURCE} VALUES (?, 'Centro', ?, DATE '2026-01-05', 120.4, 90, 160, ?, true, 'fair', 'a', "
               "TIMESTAMP '2026-01-01 10:00:00', 'b', TIMESTAMP '2026-01-01 11:00:00', 'run-1')", [store_id, category, value])


def runner(db):
    def query(sql):
        catalogs = [r[0] for r in db.execute("SELECT database_name FROM duckdb_databases()").fetchall()]
        if match := re.match(r"SHOW SCHEMAS IN (\w+)$", sql):
            assert match[1] in catalogs, f"catalog {match[1]} not found"
            return db.execute("SELECT schema_name FROM duckdb_schemas() WHERE database_name = ?", [match[1]]).fetchall()
        if match := re.match(r"SHOW TABLES IN (\w+)\.(\w+)$", sql):
            return db.execute("SELECT schema_name, table_name FROM duckdb_tables() WHERE database_name = ? AND "
                              "schema_name = ?", list(match.groups())).fetchall()
        return db.execute(sql.replace("current_timestamp()", "current_timestamp")).fetchall()

    return query


def run(db, **changed):
    messages = []
    names = {"catalog": "workspace", "schema": "retail_demo", "review_catalog": "retail_review", **changed}
    return lib.sync(runner(db), log=messages.append, **names), messages


def published(db):
    return db.execute(f"SELECT * FROM {TARGET} ORDER BY store_id, category").fetchall()


def test_only_missing_lines_are_inserted_and_existing_rows_stay():
    db = database()
    approve(db)
    inserted, messages = run(db)
    assert inserted == 1 and messages == ["source rows: 1, inserted rows: 1"]
    first = published(db)
    assert first[0][-1] is not None  # synced_at
    assert run(db)[0] == 0 and published(db) == first
    approve(db, category="Almacen", value=200)
    assert run(db)[0] == 1
    assert len(published(db)) == 2 and first[0] in published(db)


def test_a_published_row_is_not_updated():
    db = database()
    approve(db, value=130)
    run(db)
    db.execute(f"UPDATE {SOURCE} SET approved_value = 999")
    assert run(db)[0] == 0
    assert db.execute(f"SELECT approved_value FROM {TARGET}").fetchall() == [(130,)]


def test_a_missing_source_view_succeeds_with_a_message():
    db = database(source=False)
    inserted, messages = run(db)
    assert inserted == 0 and "does not exist" in messages[0]
    db.execute("CREATE SCHEMA retail_review.forecast_review")  # the schema without the view
    assert run(db)[0] == 0


def test_a_missing_catalog_fails():
    with pytest.raises(Exception, match="retail_review"):
        run(database(source=False, review_catalog=False))


def test_any_other_error_fails():
    db = database()
    db.execute(f"DROP TABLE {TARGET}")
    with pytest.raises(Exception, match="gold_forecast_approved"):
        run(db)


def test_an_identity_outside_hq_cannot_sync():
    db = database()
    approve(db)
    set_groups(db, ["retail-region-centro"])
    with pytest.raises(Exception, match="retail-hq"):
        run(db)
    assert published(db) == []


def test_names_are_validated():
    with pytest.raises(ValueError):
        run(database(), review_catalog="retail_review; DROP TABLE x")


# ---- F7b: the access mode decides the retail-hq guard ----

def statements_of(db, **changed):
    seen, query = [], runner(db)

    def record(sql):
        seen.append(sql)
        return query(sql)

    lib.sync(record, "workspace", "retail_demo", "retail_review", log=lambda message: None, **changed)
    return seen


@pytest.mark.parametrize("options", [{}, {"access_mode": "enforced"}])
def test_the_enforced_mode_runs_the_guard_first(options):
    assert lib.GUARD_SQL == ("SELECT assert_true(is_account_group_member('retail-hq'), "
                             "'The sync must run as a member of retail-hq')")
    assert statements_of(database(), **options)[0] == lib.GUARD_SQL


def test_the_open_mode_copies_without_the_guard():
    db = database()
    approve(db)
    set_groups(db, [])
    assert lib.GUARD_SQL not in statements_of(db, access_mode="open")
    assert len(published(db)) == 1


@pytest.mark.parametrize("value", ["", "Open", " open", "none", None])
def test_any_other_access_mode_is_refused_before_any_statement(value):
    def query(sql):
        raise AssertionError(f"no statement expected, got {sql}")

    with pytest.raises(ValueError, match="access_mode must be 'enforced' or 'open'"):
        lib.sync(query, "workspace", "retail_demo", "retail_review", access_mode=value)
