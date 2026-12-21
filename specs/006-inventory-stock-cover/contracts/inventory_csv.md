# Contract: inventory CSV

Header: `inventory_date,store_id,product_id,closing_stock,units_delivered,is_stockout`
Path: `<volume>/inventory/inventory_YYYY_MM.csv`; dates ISO `YYYY-MM-DD`; `is_stockout` written as `True`/`False`.
Guarantees (tested): no negative `closing_stock`; `is_stockout` implies `closing_stock` 0 and zero units sold; about 1% stock-out rows (0.8% to 1.2%); rows cover the full `store x product x day` grid (matching the sales CSVs, which already include zero-unit rows — 335 520 rows in total), with zero-unit days present and injected bad rows never produced; identical output for the same seed; `data/sales/` unchanged; day 1 and the day after a stock-out are delivery days (summed with a regular delivery on the same day); stock-out days have `units_delivered` 0.
