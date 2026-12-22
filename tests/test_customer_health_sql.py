"""Customer health score (F10): ``gold_customer_health`` and the health tags kept out of the industry, checked in DuckDB.

Fixtures are the shared ones without their id snapshots, plus ``fixtures/sql/health``. The latest opening or closing date there is
2026-12-21, so the windows are measured from that day.
"""
import shutil
from datetime import date

import pytest
from sql_harness import FIXTURES, build_database

HEALTH_TAGS = {"Health: high", "Health: medium", "Health: low"}
REFERENCE_DATE = date(2026, 12, 21)

# customer_id: (won_value_90d, open_pipeline_value, win_rate_recent, win_rate_previous, win_rate_trend,
#               days_since_last_won, points, health_level, regions)
EXPECTED = {
    10: (2400.0, 0.0, 0.75, None, "unknown", 16, 2, "medium", ["Centro"]),
    12: (2000.0, 0.0, 1.0, None, "unknown", 16, 2, "medium", ["Centro"]),
    100: (1000.0, 500.0, 2 / 3, 0.5, "up", 89, 4, "high", ["AMBA", "Centro"]),
    101: (0.0, 0.0, None, 1.0, "unknown", 180, 1, "low", ["AMBA"]),
    102: (0.0, 0.0, None, 1.0, "unknown", 181, 0, "low", []),
    103: (0.0, 700.0, None, None, "unknown", None, 1, "low", ["Centro"]),
    104: (0.0, 100.0, 0.0, 0.0, "flat", None, 1, "low", ["Centro"]),
    105: (0.0, 50.0, 1.0, None, "unknown", 100, 2, "medium", ["Centro"]),
    106: (100.0, 0.0, 1.0, 0.0, "up", 10, 3, "high", ["Centro"]),
    107: (0.0, 0.0, 0.0, 1.0, "down", 200, 0, "low", ["Centro"]),
}
COLUMNS = (
    "customer_id", "customer_name", "won_value_90d", "open_pipeline_value", "win_rate_recent", "win_rate_previous",
    "win_rate_trend", "days_since_last_won", "points", "health_level", "as_of_date", "regions",
)


def build(root):
    shutil.copytree(FIXTURES, root)
    for snapshots in (root / "odoo").glob("ids_*"):  # their snapshots would drop the records of the overlay
        shutil.rmtree(snapshots)
    shutil.copytree(FIXTURES / "health", root, dirs_exist_ok=True)
    return build_database(root)


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    return build(tmp_path_factory.mktemp("health") / "fx")


def industries(con, table):
    return dict(con.execute(f"SELECT customer_id, industry FROM {table}").fetchall())


def scores(con):
    rows = con.execute(f"SELECT {', '.join(COLUMNS)} FROM gold_customer_health ORDER BY customer_id").fetchall()
    return {row[0]: dict(zip(COLUMNS, row)) for row in rows}


# ---- industry (research D5) ----

@pytest.mark.parametrize("table", ["dim_crm_customer", "gold_crm_opportunities"])
def test_a_health_tag_listed_first_leaves_the_industry_unchanged(con, table):
    found = industries(con, table)
    assert found[100] == "Hotel" and found[105] == "Restaurant"


def test_a_company_with_only_a_health_tag_has_no_industry(con):
    assert industries(con, "dim_crm_customer")[101] is None
    assert industries(con, "gold_crm_opportunities")[101] is None


def test_the_industry_dimension_holds_no_health_tag(con):
    names = {r[0] for r in con.execute("SELECT industry FROM dim_crm_industry").fetchall()}
    assert names == {"Restaurant", "Hotel"}
    assert not names & HEALTH_TAGS


# ---- gold_customer_health (data-model.md) ----

def test_the_table_has_the_documented_columns(con):
    assert tuple(c[0] for c in con.execute("SELECT * FROM gold_customer_health").description) == COLUMNS


def test_one_row_per_company_with_opportunities(con):
    """No row for a company without opportunities (11, 108 has only a lead) or for an individual contact (900)."""
    ids = [r[0] for r in con.execute("SELECT customer_id FROM gold_customer_health").fetchall()]
    assert sorted(ids) == sorted(EXPECTED)


@pytest.mark.parametrize("customer_id", sorted(EXPECTED))
def test_every_column_matches_the_hand_computed_row(con, customer_id):
    row = scores(con)[customer_id]
    won, pipeline, recent, previous, trend, days, points, level, regions = EXPECTED[customer_id]
    assert (row["won_value_90d"], row["open_pipeline_value"]) == (won, pipeline)
    assert row["win_rate_recent"] == (None if recent is None else pytest.approx(recent))
    assert row["win_rate_previous"] == (None if previous is None else pytest.approx(previous))
    assert (row["win_rate_trend"], row["days_since_last_won"], row["points"], row["health_level"]) == (trend, days, points, level)
    assert list(row["regions"]) == regions
    assert row["as_of_date"] == REFERENCE_DATE
    assert row["customer_name"]


def test_building_twice_gives_identical_rows(con, tmp_path):
    assert scores(build(tmp_path / "again")) == scores(con)
