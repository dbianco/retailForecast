# Contract: dashboard datasets, Genie and README (F5)

A delta on [F4 consumers.md](../../004-forecast-prediction-intervals/contracts/consumers.md). If F4 has not landed, ignore the `units_p10`/`units_p90` columns below. If it has, they are already in the query. Every choice below is stated in the SQL header comment (FR-020).

## Dataset 5 `actual_and_forecast_weekly` — changed

Choice: **retail and B2B as separate series**. The `'forecast'` series stays comparable with the retail actuals and with F4's band. B2B demand is a third line, and a reader adds the two forecast lines for total demand.

Header comment addition:
```
-- Series: actual = retail sales; forecast = retail forecast (demand_type = 'retail');
--   b2b_contracts = known units from won B2B contracts (demand_type = 'b2b'). Total demand = forecast + b2b_contracts.
```

Query changes:
- The forecast branch gets `WHERE demand_type = 'retail'`. Its values equal today's values (no B2B rows before F5).
- A new third branch with the same columns: `'b2b_contracts' AS series`, `SUM(forecast_units) AS units`, and with F4 `SUM(forecast_p10) AS units_p10` and `SUM(forecast_p90) AS units_p90` (equal to `units`), `WHERE demand_type = 'b2b'`, grouped by week and category.
- `ORDER BY week, category, series` unchanged. sqlfluff LT01/LT02 as in the rest of the file.

No double count: retail and B2B rows are in different series. No silent drop: B2B rows have their own series.

Deploy order (repair round 1): datasets 5 and 6 need the `demand_type` column, which the F5 notebook writes on every run, also when it skips the B2B step. Paste the F5 versions into the dashboard only after the forecast job has run once with the F5 notebook; until then keep the previous queries. Both SQL headers state this.

## Dataset 6 `forecast_watchlist` — changed (filter only)

Choice: **retail only**. It ranks store/product pairs by backtest error, and B2B rows have neither a product nor a backtest error.

- Header comment addition: `-- Retail forecast only (demand_type = 'retail'): B2B rows have no product.`
- The subquery gets `WHERE demand_type = 'retail'`. The result is identical to today (20 rows); the filter states the choice instead of relying on the NULL `product_id` join.

## Other datasets

Datasets 1–4 and 7–10 do not read `gold_demand_forecast`, so they are unchanged.

## Genie (`genie/genie_space_setup.md`) — changed

1. Data table row: `gold_demand_forecast` | "Next 28 days of forecast units: retail per store and product (demand_type = 'retail') and known B2B contract demand per store and category (demand_type = 'b2b')". With F4: "…, with a low (p10) and high (p90) estimate on retail rows".
2. General instructions: add after the forecast bullet:
```
- gold_demand_forecast has two kinds of rows. demand_type = 'retail' rows are the model forecast per store and
  product. demand_type = 'b2b' rows are units from won B2B contracts per store and category (product_id is NULL):
  monthly contract value / average category price / days in the month, from the contract start date. They hold no
  customer names. For "total demand" of a store or category, sum forecast_units over both kinds of rows; this is
  allowed because both are units (unlike retail revenue and B2B contract value, which must never be added).
  For product-level questions use only demand_type = 'retail'. Say "including business contracts" when B2B rows
  are included.
```
3. Sample questions: add "How much Household demand does Cordoba Shopping have next week, including business contracts?". Existing questions are unchanged, so there is one more than before: 11 if F4 has landed, 10 if not.

## README (`README.md`) — changed (FR-021, SC-006)

- Demand forecast section, a new paragraph **B2B contracts as known demand**: the conversion rule and its assumptions (FR-001: steady daily consumption, category average net price over 28 days with list-price fallback, the whole value in one category, fulfilled by the serving store, start-date default and clamp, end date). Why it is added next to the model rather than learned (research R1). The two row types and how to total them. The latest backtest comparison (`b2b_wape_*` for the three groups, with the retail-only actuals note).
- A new paragraph **Odoo representation of category and contract dates**: options A–D from research R4, the choice (manual custom fields plus an inherited view), why no custom module, the fallback, and the rollout for an existing database (`--fields-only`, then one `--full` extract; research R7).
- Dashboard table row "Actual vs. forecast": add "B2B contract demand as a separate line".
- Genie paragraph: update the number of sample questions and mention B2B demand.
- "What's next" list: remove the "Use B2B in the forecast" bullet (now done).
