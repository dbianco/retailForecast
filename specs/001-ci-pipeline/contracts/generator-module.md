# Contract: `src/generate_data_lib.py`

## Public interface
- `SEED = 42`, `START`, `END`, `PROMO_END`, `MONTHS_TO_WRITE`: unchanged values.
- `build_dimensions(rng) -> (stores, products)`, `build_promotions(rng, products, stores) -> DataFrame`, `build_sales(rng, stores, products, promos) -> DataFrame`: unchanged signatures and behavior.
- `generate(out_dir: str | None = None, seed: int = SEED) -> dict[str, DataFrame]`: builds all tables with `np.random.default_rng(seed)` in the original order (dimensions, promotions, sales); when `out_dir` is given, writes the same CSV layout as today (`stores/`, `products/` without `base_daily_units`, `promotions/`, `sales/sales_YYYY_MM.csv`). Returns keys `stores`, `products`, `promotions`, `sales`.
- Importing the module has no side effects (no file writes, no `dbutils`).

## Notebook wrapper `src/01_generate_data.py`
- Keeps `# Databricks notebook source` header, markdown cells and `output_dir()` (widget or CLI argument or `./data`).
- Imports `generate_data_lib` and calls `generate(output_dir())`, then prints the same summary line.
- `python src/01_generate_data.py ./data` output must be byte-identical to current `data/` for sales, stores, products, promotions.

## Test expectations
- Default generation: sales rows 335,520; null `store_id` 167; negative `units_sold` 168.
- Two calls with the same seed give equal DataFrames and equal files; a different seed differs.
