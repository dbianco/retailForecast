"""The stack's README names the intervals and the threshold that its configuration enforces (F13, FR-018)."""
from __future__ import annotations

from pathlib import Path

README = Path(__file__).resolve().parents[2] / "observability" / "local" / "README.md"


def test_observability_local_readme_states_intervals():
    text = README.read_text()

    assert "| Scrape interval | 5 s |" in text
    assert "| Evaluation interval | 5 s |" in text
    assert "offset age above 300 s" in text
