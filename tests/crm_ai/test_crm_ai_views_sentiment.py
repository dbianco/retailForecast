"""F16: the sentiment input view, the display view and dashboard dataset 12."""
import json

import pytest
from sql_harness import ACCESS_SQL, ROOT, load_access_functions, set_groups

QUERY_FILE = ROOT / "src" / "03_dashboard_queries.sql"
DASHBOARD = ROOT / "src" / "dashboards" / "retail_sales_demand.lvdash.json"
CENTRO, AMBA = "retail-region-centro", "retail-region-amba"


@pytest.fixture
def described(crm):
    crm.describe(1, "We are excited to start")
    crm.describe(101, "They are frustrated with delays")
    crm.health()
    return crm


def labels(crm):
    return dict(crm.rows("SELECT opportunity_id, sentiment FROM gold_opportunity_sentiment"))


def test_one_row_per_opportunity_without_the_description(described):
    described.fill()
    found = labels(described)
    assert sorted(found) == described.opportunities()
    assert found[1] == "positive" and found[101] == "negative" and found[3] == "no label"
    columns = [c[0] for c in described.con.execute("SELECT * FROM gold_opportunity_sentiment").description]
    assert columns == ["opportunity_id", "opportunity_name", "customer_name", "region", "stage", "status", "opened_date",
                       "sentiment"]


def test_the_first_4000_characters_are_hashed_and_sent(described):
    described.describe(1, "a" * 5000)
    described.fill()
    sent = [text for _, text, _ in described.model.items if text.startswith("aaa")]
    assert sent == ["a" * 4000]
    described.describe(1, "a" * 4000 + "changed tail")
    assert described.fill()["sentiment_calls"] == 0 and labels(described)[1] == "neutral"


def test_no_label_when_the_text_or_the_settings_differ(described):
    described.fill()
    described.describe(1, "Something else")
    assert labels(described)[1] == "no label" and labels(described)[101] == "negative"
    described.con.execute("UPDATE gold_opportunity_sentiment_cache SET model_pin = 'old'")
    assert labels(described)[101] == "no label"


def test_a_one_region_reader_sees_only_that_region_also_after_a_move(described):
    described.fill()
    load_access_functions(described.con, groups=(CENTRO,), path=ACCESS_SQL)
    regions = {r[0] for r in described.rows("SELECT region FROM gold_opportunity_sentiment")}
    assert regions == {"Centro"} and 1 in labels(described)
    described.con.execute("UPDATE gold_crm_opportunities SET region = 'AMBA' WHERE opportunity_id = 1")
    assert 1 not in labels(described)
    set_groups(described.con, (AMBA,))
    assert 1 in labels(described)


def test_open_mode_a_user_in_no_group_sees_every_row(described):
    described.fill()
    load_access_functions(described.con, groups=(), path=ROOT / "src" / "05_access_control_open.sql")
    assert sorted(labels(described)) == described.opportunities()


def dataset_query(name):
    doc = json.loads(DASHBOARD.read_text())
    (dataset,) = [d for d in doc["datasets"] if d["name"] == name]
    return "".join(dataset["queryLines"])


def test_dataset_12_lists_newest_first_and_breaks_ties_by_id(described):
    described.con.execute("UPDATE gold_crm_opportunities SET opened_date = DATE '2026-01-01'")
    described.con.execute("UPDATE gold_crm_opportunities SET opened_date = DATE '2026-02-01' WHERE opportunity_id IN (101, 3)")
    described.con.execute("UPDATE gold_crm_opportunities SET opportunity_name = CAST(opportunity_id AS VARCHAR)")
    cursor = described.con.execute(dataset_query("crm_opportunity_sentiment"))
    assert [c[0] for c in cursor.description] == ["opportunity_name", "customer_name", "region", "stage", "status",
                                                  "sentiment"]
    names = [int(r[0]) for r in cursor.fetchall()]
    others = [i for i in described.opportunities() if i not in (3, 101)]
    assert names == [3, 101, *others]
