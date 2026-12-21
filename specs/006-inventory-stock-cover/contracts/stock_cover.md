# Contract: `gold_stock_cover` and `replenishment_params`

Column list and rules are in [data-model.md](../data-model.md). Guarantees (tested in DuckDB):
- exactly one row per store and product, all with the latest `inventory_date`;
- stock 30, forecast 10 per day over 7 days gives `cover_days` 3.0; zero forecast gives NULL and `at_risk` false; zero stock with positive forecast gives 0;
- fewer than 7 forecast days after the inventory date gives `days_used` below 7, the pair stays;
- suggested order: lead-time demand 40, safety stock 10, stock 20 gives 30; never negative;
- pairs missing inventory or forecast are absent, no duplicates.
