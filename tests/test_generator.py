import subprocess
import sys
from pathlib import Path

import pandas as pd


def test_reproducible_generator(tmp_path):
    script = Path(__file__).resolve().parents[1] / "src/01_generate_data.py"
    first, second = tmp_path / "first", tmp_path / "second"
    for output in (first, second):
        subprocess.run(
            [sys.executable, str(script), str(output)], check=True, cwd=tmp_path
        )
    files = {p.relative_to(first) for p in first.rglob("*.csv")}
    assert len(files) == 26
    assert files == {p.relative_to(second) for p in second.rglob("*.csv")}
    for path in files:
        assert (first / path).read_bytes() == (second / path).read_bytes(), path
    for name, count in [("stores", 12), ("products", 40), ("promotions", 192)]:
        assert len(pd.read_csv(first / name / (name + ".csv"))) == count
    months = sorted((first / "sales").glob("*.csv"))
    assert len(months) == 23
    sales = pd.concat(map(pd.read_csv, months), ignore_index=True)
    missing, negative = sales.store_id.isna(), sales.units_sold < 0
    assert len(sales) == 335520
    assert missing.sum() == 167
    assert negative.sum() == 168
    assert (missing | negative).sum() == 335
