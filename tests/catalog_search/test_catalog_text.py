"""F15: the text rule of src/07_catalog_documents.sql, run in DuckDB, and the cutter that the notebook uses."""
import duckdb
import pytest
from sql_harness import ROOT

from catalog_search_lib import extract_text_rule

SQL_FILE = ROOT / "src" / "07_catalog_documents.sql"


def run_rule(rows):
    """Run the marked SELECT over ``rows`` of (product_id, name, category, description)."""
    con = duckdb.connect(":memory:")
    con.execute("CREATE TABLE catalog_inputs (product_id VARCHAR, product_name VARCHAR, category VARCHAR, description VARCHAR)")
    con.executemany("INSERT INTO catalog_inputs VALUES (?, ?, ?, ?)", rows)
    rule = extract_text_rule(SQL_FILE.read_text())
    return {r[0]: r[1] for r in con.execute(f"SELECT product_id, search_text FROM ({rule})").fetchall()}


@pytest.mark.parametrize("description, expected", [
    ("Fresh and cold", "Cola 2.25L Beverages Fresh and cold"),
    (None, "Cola 2.25L Beverages"),
    ("", "Cola 2.25L Beverages"),
    ("   ", "Cola 2.25L Beverages"),
    ("  padded  ", "Cola 2.25L Beverages padded"),
])
def test_description_cases(description, expected):
    assert run_rule([("P1", "Cola 2.25L", "Beverages", description)]) == {"P1": expected}


def test_name_and_category_only():
    assert run_rule([("P1", "Milk 1L", "Dairy", None)])["P1"] == "Milk 1L Dairy"


def test_extra_spaces_around_fields_do_not_double_up():
    text = run_rule([("P1", "  Milk 1L ", " Dairy  ", " fresh ")])["P1"]
    assert text == "Milk 1L Dairy fresh"
    assert "  " not in text


def test_no_leading_or_trailing_space_and_never_null():
    rows = [("P1", "A", "B", None), ("P2", "A", "B", "x"), ("P3", " A ", "B", "  ")]
    texts = run_rule(rows)
    assert all(t is not None and t == t.strip() for t in texts.values())


@pytest.mark.parametrize("name, category, description", [
    ("Milk", "", "fresh"), ("", "Dairy", "fresh"), ("  ", "  ", None), ("Milk", "Dairy", "  "), ("Milk", None, "fresh"),
])
def test_sql_and_python_text_rules_agree_on_blank_parts(name, category, description):
    from catalog_search_lib import build_text

    assert run_rule([("P1", name, category, description)])["P1"] == build_text(name, category, description)


def test_the_sql_file_has_no_create_or_insert_statement():
    code = "\n".join(line for line in SQL_FILE.read_text().splitlines() if not line.lstrip().startswith("--")).upper()
    assert "CREATE" not in code and "INSERT" not in code
    assert extract_text_rule(SQL_FILE.read_text()).lstrip().upper().startswith("SELECT")


def test_extract_drops_text_before_and_after_the_markers():
    sql = "SELECT 'before';\n-- text rule begin\nSELECT 1 AS x\n-- text rule end\nSELECT 'after'"
    assert extract_text_rule(sql) == "SELECT 1 AS x"


@pytest.mark.parametrize("sql", [
    "SELECT 1\n-- text rule end",
    "-- text rule begin\nSELECT 1",
    "SELECT 1",
    "-- text rule end\nSELECT 1\n-- text rule begin",
])
def test_a_missing_or_misplaced_marker_raises(sql):
    with pytest.raises(ValueError):
        extract_text_rule(sql)
