"""``genie/instructions.txt`` is the single tracked copy of the Genie general instructions.

The text is pasted by hand into the Genie space, so nothing can run it. These tests keep it honest instead: every table or
view it names exists in the code and is listed in the guide, the values it states for the F16 views and the health level
come from the SQL that produces them, and the guide does not keep a second copy of the text.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTRUCTIONS = (ROOT / "genie" / "instructions.txt").read_text(encoding="utf-8")
GUIDE = (ROOT / "genie" / "genie_space_setup.md").read_text(encoding="utf-8")
SRC_FILES = [p for p in (ROOT / "src").rglob("*") if p.suffix in {".sql", ".py"}]
SRC = {p: p.read_text(encoding="utf-8") for p in SRC_FILES}
NAMES = sorted(set(re.findall(r"\b(?:gold|dim)_[a-z0-9_]+|forecast_accuracy\b|sales_metrics\b", INSTRUCTIONS)))
# Genie allows long instructions, but a short text is followed better: this catches an accidental paste of something else
MAX_CHARS = 12_000


def _defined(name: str) -> bool:
    ddl = re.compile(
        rf"CREATE\s+(?:OR\s+(?:REFRESH|REPLACE)\s+)?(?:MATERIALIZED\s+VIEW|STREAMING\s+TABLE|TABLE|VIEW)\s+"
        rf"(?:IF\s+NOT\s+EXISTS\s+)?(?:workspace\.retail_demo\.)?{name}\b",
        re.IGNORECASE,
    )
    written_by_a_notebook = re.compile(rf"['\"\.]{name}['\"\s]")
    return any(ddl.search(text) or (path.suffix == ".py" and written_by_a_notebook.search(text)) for path, text in SRC.items())


def test_the_file_is_plain_text_of_a_sensible_size():
    assert INSTRUCTIONS.startswith("You answer questions about")
    assert INSTRUCTIONS.endswith("\n") and not INSTRUCTIONS.endswith("\n\n")
    assert "\t" not in INSTRUCTIONS and "```" not in INSTRUCTIONS
    assert len(INSTRUCTIONS) < MAX_CHARS


def test_every_object_named_exists_in_the_code():
    new_in_this_version = {"gold_customer_health", "gold_opportunity_sentiment", "gold_weekly_at_risk_digest"}
    assert new_in_this_version | {"gold_demand_forecast"} <= set(NAMES)
    assert [n for n in NAMES if not _defined(n)] == []


def test_every_object_named_is_listed_in_the_guide_data_table():
    table = GUIDE.split("## Data", 1)[1].split("## General instructions", 1)[0]
    assert [n for n in NAMES if f"`{n}`" not in table] == []


def test_the_values_stated_for_the_views_come_from_their_sql():
    setup = (ROOT / "src" / "09_crm_ai_setup.sql").read_text(encoding="utf-8")
    for state in ("digest", "nothing_at_risk", "not_available"):
        assert f"'{state}'" in setup and state in INSTRUCTIONS
    assert "'no label'" in setup and "'no label'" in INSTRUCTIONS
    pipeline = (ROOT / "src" / "pipeline" / "crm_pipeline.sql").read_text(encoding="utf-8")
    for level in ("low", "medium", "high"):
        assert f"'{level}'" in pipeline
    # the digest names at most five customers per region: the instructions say so, the view enforces it
    assert "at most five" in INSTRUCTIONS
    assert re.search(r"position\s*<=\s*5\b", setup)


def test_the_guide_points_to_the_file_and_keeps_no_second_copy():
    assert "instructions.txt" in GUIDE
    assert INSTRUCTIONS.splitlines()[0] not in GUIDE
    assert "never add them together" not in GUIDE.split("## General instructions", 1)[1].split("## Sharing", 1)[0]
