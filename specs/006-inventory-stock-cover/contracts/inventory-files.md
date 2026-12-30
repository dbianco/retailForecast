# Contract: generator inventory output (F6)

Producer: `src/01_generate_data.py` (local `python src/01_generate_data.py <out>`, or the Databricks notebook writing to `/Volumes/workspace/retail_demo/raw`). Consumer: `bronze_inventory` (Auto Loader) and the generator tests.

## Files

- Path: `<out>/inventory/inventory_YYYY_MM.csv.gz`, one file per month of the sales period, the same months as `<out>/sales/sales_YYYY_MM.csv` (including `MONTHS_TO_WRITE`). 23 files on demo data.
- Gzip-compressed CSV, UTF-8, header row, comma separator, `\n` line endings (pandas default), no index column. Written with `compression={"method": "gzip", "mtime": 0, "compresslevel": 1}` so the gzip header has no timestamp (research R1). Level 1 (implement repair round 1 amendment; the original text gave no level, so Python's default 9 applied) keeps the 23 writes fast in every generator run, including the three test runs; the files are about 15% larger. The committed `data/inventory/` files were written at level 1.
- Byte identity of the **compressed** files depends on the zlib build as well as the level and the write pattern (pandas feeds the compressor through a text wrapper; locally, compressing the same text in one direct write gave different bytes). The decompressed CSV text is the reproducibility contract; the gzip bytes are reproducible with the same Python/zlib build. A compressed-byte mismatch with identical decompressed text means a different zlib, not a data change (see T011).
- Rows sorted by `stock_date`, `store_id`, `product_id` (the same order as the sales files).

## Columns

| Column | CSV text | Spark type in silver | Meaning |
|---|---|---|---|
| `stock_date` | `YYYY-MM-DD` | DATE | day |
| `store_id` | `S01`…`S12` | STRING | |
| `product_id` | `P001`…`P040` | STRING | |
| `opening_stock` | integer ≥ 0 | INT | previous day's closing stock; opening stock on the first day (not a delivery; sized separately from any day 0 receipt, research R2) |
| `units_received` | integer ≥ 0 | INT | units delivered that day |
| `units_sold` | integer ≥ 0 | INT | true units drawn (never corrupted) |
| `closing_stock` | integer ≥ 0 | INT | `opening_stock + units_received − units_sold` |
| `is_stockout` | `0` or `1` | BOOLEAN | kept stock-out mask |

No other columns. No inventory row is corrupted on purpose (the 335 bad rows exist only in the sales files).

## Guarantees

The rules V1–V10 in [../data-model.md](../data-model.md) §2 and the day states in §3, in particular:
1. 335,520 rows on demo data; one per store, product and day.
2. Balance on every row; `opening_stock` of day t = `closing_stock` of day t−1.
3. Flagged ⇒ closing 0, sold 0, received 0. Closing 0 ⇒ flagged or tail. No negative value.
4. Every delivery (`units_received > 0`) is on a cycle day or a recovery day, never on a flagged day or a tail day after the sell-out day, and never in an all-tail stretch. Conversely, every cycle or recovery day that US1.5 lists (not flagged, not a tail day after the sell-out day, not in an all-tail stretch, not skipped by research R3 / FR-006(a2)) has `units_received > 0`; the set is exactly data-model V8's. **Day 0** is a cycle day like any other: it has `units_received > 0` exactly when it is an unflagged cycle day that R3 keeps, and `units_received = 0` otherwise (including when it is unflagged but not a cycle day). The opening stock is never a delivery: it is the day 0 `opening_stock`, positive exactly when day 0 is unflagged and the first stretch has sales (FR-003), and it does not replace a day 0 cycle receipt.
5. Determinism: two runs with the same `SEED` write byte-identical inventory files; the existing outputs (stores, products, promotions, the 23 sales files with their 335 bad rows, and the empty `odoo_reconcile/` folders) are byte-identical to the pre-F6 generator.
6. F1's `test_runs_are_byte_identical` still sees exactly 26 `*.csv` files (the inventory files end in `.csv.gz`).

## Generator changes (shape only; code belongs to implementation)

- `build_sales` keeps the mask (`stockout = rng.random(units.shape) < 0.01; units[stockout] = 0`, one draw as today) and also returns `units` (before corruption), `stockout` and `mu`.
- New pure `build_inventory(...)` (research R2, R3); new constants `SAFETY_DAYS = 4`, `INVENTORY_SEED_KEY = 6` (used as `np.random.default_rng([SEED, INVENTORY_SEED_KEY])`), cycle bounds 2 and 7; cycles and phases drawn in two vectorized calls on a stores × products array (research R4).
- `main()` writes inventory after the sales files and prints the inventory row count; the module ends with `if __name__ == "__main__": main()` so tests can import it.
- The notebook header table gains an `inventory/` row.
