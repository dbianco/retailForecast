"""Data generator (FR-005, FR-006): row counts per file, bad rows, reproducibility (data-model.md §2)."""
import calendar
import hashlib
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "src" / "01_generate_data.py"
DATA = ROOT / "data"
STORES, PRODUCTS = 12, 40


def _snapshot(directory):
    return {
        str(p.relative_to(directory)): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest())
        for p in directory.rglob("*")
        if p.is_file()
    }


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    """Run the generator twice into a temp dir (never into data/)."""
    tmp = tmp_path_factory.mktemp("generator")
    before = _snapshot(DATA) if DATA.exists() else {}
    outputs = []
    for name in ("run_a", "run_b"):
        out = tmp / name
        subprocess.run(
            [sys.executable, str(SCRIPT), str(out)],
            cwd=tmp,
            check=True,
        )
        outputs.append(out)
    after = _snapshot(DATA) if DATA.exists() else {}
    return outputs, before, after


@pytest.fixture(scope="module")
def sales(runs):
    (first, _), _, _ = runs
    months = sorted((first / "sales").glob("sales_*.csv"))
    return {m.stem: pd.read_csv(m) for m in months}


def test_runs_are_byte_identical(runs):
    (first, second), _, _ = runs
    files = {p.relative_to(first) for p in first.rglob("*.csv")}
    assert len(files) == 26
    assert files == {p.relative_to(second) for p in second.rglob("*.csv")}
    for path in sorted(files):
        assert (first / path).read_bytes() == (second / path).read_bytes(), path


@pytest.mark.parametrize(
    "name, count", [("stores", STORES), ("products", PRODUCTS), ("promotions", 192)]
)
def test_dimension_row_counts(runs, name, count):
    (first, _), _, _ = runs
    assert len(pd.read_csv(first / name / f"{name}.csv")) == count


def test_sales_rows_per_monthly_file(sales):
    expected_months = [
        f"sales_{y}_{m:02d}" for y in (2025, 2026) for m in range(1, 13)
    ][:23]
    assert sorted(sales) == expected_months
    for stem, frame in sales.items():
        year, month = map(int, stem.split("_")[1:])
        days = calendar.monthrange(year, month)[1]
        assert len(frame) == days * STORES * PRODUCTS, stem
    assert sum(map(len, sales.values())) == 335_520


def test_exactly_335_bad_rows(sales):
    frame = pd.concat(sales.values(), ignore_index=True)
    missing, negative = frame.store_id.isna(), frame.units_sold < 0
    assert missing.sum() == 167
    assert negative.sum() == 168
    assert not (missing & negative).any()
    assert (missing | negative).sum() == 335


def test_data_dir_untouched(runs):
    _, before, after = runs
    assert before == after


def test_reconcile_folders_created(runs):
    """F3 research R14: empty odoo_reconcile/snapshots and approvals folders exist after a run."""
    (first, second), _, _ = runs
    for out in (first, second):
        for folder in ("odoo_reconcile/snapshots", "odoo_reconcile/approvals"):
            path = out / folder
            assert path.is_dir(), path
            assert list(path.iterdir()) == [], path
