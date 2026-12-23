"""F16: a database with a few described opportunities and at-risk customers, shared by the fill and view tests."""
import shutil

import pytest
from sql_harness import FIXTURES
from stubs import StandInModel, build_crm_ai_db, duckdb_query, setup_sql

import crm_ai_lib as lib


class Crm:
    """A DuckDB pipeline database with the F16 objects, its stand-in model and the fill."""

    def __init__(self, con):
        self.con = con
        self.query = duckdb_query(con)
        self.model = StandInModel()

    def fill(self, sql=None):
        self.model.items.clear()
        return lib.run_fill(self.query, self.model, sql or setup_sql(), emit=lambda message: None)

    def rows(self, sql):
        return self.con.execute(sql).fetchall()

    def describe(self, opportunity_id, text):
        self.con.execute("UPDATE silver_crm_opportunities SET description_text = ? WHERE opportunity_id = ?",
                         [text, opportunity_id])

    def opportunities(self):
        return [r[0] for r in self.rows("SELECT opportunity_id FROM gold_crm_opportunities ORDER BY opportunity_id")]

    def health(self, *customers):
        """Replace the health rows. A customer is ``(id, name, points, pipeline, regions)``; all are at risk."""
        self.con.execute("DELETE FROM gold_customer_health")
        for customer_id, name, points, pipeline, regions in customers:
            self.con.execute(
                "INSERT INTO gold_customer_health (customer_id, customer_name, won_value_90d, open_pipeline_value, "
                "win_rate_trend, days_since_last_won, points, health_level, regions) VALUES (?, ?, 0, ?, 'down', NULL, ?, "
                "'low', ?)", [customer_id, name, pipeline, points, regions])


@pytest.fixture
def crm(tmp_path):
    root = tmp_path / "fx"
    shutil.copytree(FIXTURES, root)
    shutil.copytree(FIXTURES / "access", root, dirs_exist_ok=True)
    return Crm(build_crm_ai_db(root))
