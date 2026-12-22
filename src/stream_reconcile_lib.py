"""The comparison ``SELECT`` of ``01c_stream_reconciliation.sql`` (F12), so the local check runs the view's own text."""
from __future__ import annotations

from pathlib import Path

SQL_FILE = Path(__file__).resolve().parent / "01c_stream_reconciliation.sql"
BEGIN = "-- comparison:begin"
END = "-- comparison:end"


def comparison_sql(path: Path = SQL_FILE) -> str:
    """The text between the two markers; it reads ``silver_sales`` and ``bronze_sales_stream`` and knows no region."""
    text = Path(path).read_text()
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) > text.index(END):
        raise ValueError(f"{path} needs exactly one '{BEGIN}' followed by one '{END}'")
    return text[text.index(BEGIN) + len(BEGIN):text.index(END)].strip()
