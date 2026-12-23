"""F16: the digest input view, the display view and dashboard dataset 13."""
import pytest
from sql_harness import ACCESS_SQL, filtered_rows, load_access_functions

CENTRO = "retail-region-centro"


def inputs(crm):
    return {r[0]: r[1:] for r in crm.rows("SELECT region, input_text, customer_names, input_hash FROM v_crm_digest_input")}


def display(crm):
    return {r[0]: r[1:] for r in crm.rows("SELECT region, state, message, customers, week_start FROM gold_weekly_at_risk_digest")}


def test_ranking_ties_and_at_most_five(crm):
    crm.health((1, "Third", 1, 900.0, ["Centro"]), (2, "Second", 0, 5.0, ["Centro"]), (3, "First", 0, 10.0, ["Centro"]),
               (5, "Fifth", 1, 100.0, ["Centro"]), (4, "Fourth", 1, 100.0, ["Centro"]), (6, "Sixth", 1, 1.0, ["Centro"]))
    assert inputs(crm)["Centro"][1] == "First, Second, Third, Fourth, Fifth"


def test_fewer_than_five_multi_region_and_no_region(crm):
    crm.health((1, "Both", 0, 5.0, ["Centro", "AMBA"]), (2, "Nowhere", 0, 5.0, []))
    assert {region: row[1] for region, row in inputs(crm).items()} == {"Centro": "Both", "AMBA": "Both"}


def test_only_the_listed_figures_and_no_email(crm):
    crm.health((1, "Alpha", 1, 250.4, ["Centro"]))
    assert inputs(crm)["Centro"][0] == ("Alpha: health points 1, open pipeline 250 USD, won in the last 90 days 0 USD, "
                                        "win rate trend down, days since the last win never won")


def test_healthy_customers_are_left_out(crm):
    crm.health((1, "Alpha", 1, 0.0, ["Centro"]))
    crm.con.execute("UPDATE gold_customer_health SET health_level = 'medium'")
    assert inputs(crm) == {}


def test_the_three_states(crm):
    crm.health((1, "Alpha", 0, 0.0, ["Centro"]))
    before = display(crm)
    assert before["Centro"][:3] == ("not_available", "No digest for this week yet.", None)
    assert before["AMBA"][:3] == ("nothing_at_risk", "Nothing at risk.", None) and before["AMBA"][3] is None
    crm.fill()
    state, message, customers, week = display(crm)["Centro"]
    assert (state, customers) == ("digest", "Alpha") and message.startswith("Canned digest") and week.weekday() == 0
    assert len(crm.rows("SELECT region FROM gold_weekly_at_risk_digest")) == len(display(crm))


@pytest.mark.parametrize("change", [
    "UPDATE gold_weekly_at_risk_digest_cache SET week_start = week_start - 7",
    "UPDATE gold_weekly_at_risk_digest_cache SET model_pin = 'old'",
    "UPDATE gold_customer_health SET open_pipeline_value = 1",
])
def test_outdated_digests_are_never_shown(crm, change):
    crm.health((1, "Alpha", 0, 0.0, ["Centro"]))
    crm.fill()
    crm.con.execute(change)
    assert display(crm)["Centro"][:3] == ("not_available", "No digest for this week yet.", None)


def test_a_one_region_reader_gets_the_same_input_and_no_other_region(crm):
    crm.health((10, "Shared", 0, 5.0, ["Centro", "AMBA"]), (14, "Palermo only", 0, 9.0, ["AMBA"]))
    crm.fill()
    hq_hash = inputs(crm)["Centro"][2]
    load_access_functions(crm.con, groups=(CENTRO,), path=ACCESS_SQL)
    # A DuckDB view reads its base tables unfiltered, so apply the any-region filter of the pipeline to the health table
    visible = filtered_rows(crm.con, "gold_customer_health")
    assert len(visible) < crm.rows("SELECT count(*) FROM gold_customer_health")[0][0]
    crm.con.register("visible", visible)
    crm.con.execute("CREATE TEMP TABLE kept AS SELECT customer_id FROM visible")
    crm.con.execute("DELETE FROM gold_customer_health WHERE customer_id NOT IN (SELECT customer_id FROM kept)")
    assert inputs(crm)["Centro"][2] == hq_hash
    shown = display(crm)
    assert set(shown) == {"Centro"} and shown["Centro"][0] == "digest"


def test_dataset_13_is_ordered_by_region(crm):
    from test_crm_ai_views_sentiment import dataset_query
    crm.health((1, "Alpha", 0, 0.0, ["Centro"]))
    cursor = crm.con.execute(dataset_query("crm_at_risk_digest"))
    assert [c[0] for c in cursor.description] == ["region", "week_start", "message", "customers"]
    regions = [r[0] for r in cursor.fetchall()]
    assert regions == sorted(regions) and "Centro" in regions
