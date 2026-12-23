"""F16: the offline stand-ins. ``StandInModel`` answers from fixtures in place of ``ai_query``; ``duckdb_query`` is the
``query(sql, args)`` of ``crm_ai_lib`` over a DuckDB connection; ``build_crm_ai_db`` builds the pipeline and the F16 SQL.

The answers are canned: they show the mechanism, never what a model would say.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from sql_harness import CRM_AI_SETUP_SQL, FIXTURES, adapt, build_database, load_crm_ai

ANSWERS = Path(__file__).resolve().parent.parent / "fixtures" / "crm_ai" / "answers.json"
SCHEMA_PREFIX = "workspace.retail_demo."


class StandInModel:
    """``call(items, settings)`` of the feature. ``behaviour`` maps a text fragment to ``error``, ``empty`` or a literal
    answer; ``broken`` is a set of fragments that make the whole query of their chunk fail."""

    def __init__(self, answers: Path = ANSWERS):
        self.answers = json.loads(Path(answers).read_text(encoding="utf-8"))
        self.behaviour: dict[str, str] = {}
        self.broken: set[str] = set()
        self.items: list[tuple] = []

    def count(self, kind: str) -> int:
        return sum(1 for item in self.items if item[2] == kind)

    def __call__(self, items, settings):
        if not settings.model_pin:
            raise ValueError("a request needs a settings identifier (model_pin)")
        self.items.extend(items)
        if any(fragment in text for _, text, _ in items for fragment in self.broken):
            raise RuntimeError("the query failed")
        return [self._answer(*item) for item in items]

    def _answer(self, input_hash, text, kind):
        for fragment, behaviour in self.behaviour.items():
            if fragment in text:
                if behaviour == "error":
                    return input_hash, None, "quota exceeded"
                return input_hash, None if behaviour == "empty" else behaviour, None
        if kind == "digest":
            return input_hash, self.answers["digest"], None
        lowered = text.lower()
        found = next((label for word, label in self.answers["sentiment"] if word in lowered), None)
        return input_hash, found or self.answers["sentiment_default"], None


def duckdb_query(con):
    def query(sql, args=None):
        statement = adapt(sql).replace(SCHEMA_PREFIX, "")
        if args:
            statement = re.sub(r"(?<![:\w]):([a-z]\w*)", r"$\1", statement)
        return con.execute(statement, args).fetchall() if args else con.execute(statement).fetchall()

    return query


def build_crm_ai_db(fixtures: Path = FIXTURES):
    con = build_database(fixtures)
    load_crm_ai(con)
    return con


def setup_sql() -> str:
    return CRM_AI_SETUP_SQL.read_text()
