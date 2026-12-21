"""Guards for the synthetic data generator: sizes, deliberate bad rows and seed determinism."""
import hashlib
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

import generate_data_lib as gen


@pytest.fixture(scope="module")
def tables():
    return gen.generate()


def _hashes(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*.csv"))}


def test_default_dataset_sizes(tables):
    assert len(tables["stores"]) == 12
    assert len(tables["products"]) == 40
    assert len(tables["sales"]) == 335_520  # 699 days x 12 stores x 40 products


def test_deliberate_bad_rows_are_injected(tables):
    sales = tables["sales"]
    no_store = int(sales["store_id"].isna().sum())
    negative = int((sales["units_sold"] < 0).sum())
    assert no_store == 167
    assert negative == 168
    assert no_store + negative == 335


def test_generate_returns_all_tables_without_writing_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = gen.generate(None)
    assert set(result) == {"stores", "products", "promotions", "sales", "inventory"}
    assert list(tmp_path.iterdir()) == []


def test_same_seed_gives_identical_files(tmp_path):
    gen.generate(str(tmp_path / "a"), seed=42)
    gen.generate(str(tmp_path / "b"), seed=42)
    first, second = _hashes(tmp_path / "a"), _hashes(tmp_path / "b")
    assert first and first == second


def test_different_seed_gives_different_sales(tmp_path):
    gen.generate(str(tmp_path / "a"), seed=42)
    gen.generate(str(tmp_path / "b"), seed=43)
    assert _hashes(tmp_path / "a") != _hashes(tmp_path / "b")


def test_files_follow_the_pipeline_layout(tmp_path):
    gen.generate(str(tmp_path))
    assert (tmp_path / "stores" / "stores.csv").exists()
    assert (tmp_path / "products" / "products.csv").exists()
    assert (tmp_path / "promotions" / "promotions.csv").exists()
    assert (tmp_path / "sales" / "sales_2025_01.csv").exists()
    products_header = (tmp_path / "products" / "products.csv").read_text().splitlines()[0]
    assert "base_daily_units" not in products_header


def test_importing_the_module_has_no_side_effects(tmp_path):
    code = "import generate_data_lib, os; assert 'dbutils' not in dir(generate_data_lib); print(sorted(os.listdir('.')))"
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, env={"PYTHONPATH": str(Path(gen.__file__).parent)},
        capture_output=True, text=True, check=True,
    )
    assert result.stdout.strip() == "[]"


def test_default_seed_reproduces_the_committed_sample_data(tmp_path):
    """data/ is the pre-generated sample; the default seed must keep producing it."""
    gen.generate(str(tmp_path))
    repo_data = Path(__file__).resolve().parents[1] / "data"
    for rel in ["stores/stores.csv", "products/products.csv", "promotions/promotions.csv", "sales/sales_2025_01.csv"]:
        # Compare parsed frames, not bytes: line endings or float formatting of another platform are not a regression
        pd.testing.assert_frame_equal(pd.read_csv(tmp_path / rel), pd.read_csv(repo_data / rel), obj=rel)
