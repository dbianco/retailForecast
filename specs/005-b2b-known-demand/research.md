# Research: B2B Contracts as Known Future Demand

No NEEDS CLARIFICATION remain. Each item records the decision, why, and what else was considered.

## R1. How the category is represented in Odoo (FR-012)

**Decision**: A standard Odoo CRM tag with a reserved prefix, `Cat: Dairy`, next to the existing store tag (`S04 Nueva Cordoba`). One category tag per opportunity. `dim_crm_tag` gets a `category` column parsed with the same regex style as `store_id`. No custom module.

**Rationale**: Tags are already extracted (`crm.tag`) and already carry the store link, so the extract and the pipeline need no new model and no new field in `MODELS`. Free Edition cannot run Odoo, so the demo uses the Docker Odoo with stock apps; a tag works there without installing anything.

**Alternatives**:
- *Product line* (`crm.lead` has no product lines in standard CRM; they come from Sales quotation lines): needs the Sales app, a quotation per deal, and one line per product, which models a quote, not a category. Rejected, but it is the right choice if contracts later need real SKUs and quantities.
- *Custom field* (`x_category` selection, added through Studio or a module): cleanest data, but Studio is Enterprise-only and a module means code to maintain and install on every Odoo. Rejected for now; revisit if tag misuse shows up (typos, two tags).
- *Custom module*: not used. The need is one value per opportunity; a tag meets it. Trigger to revisit: more than one structured attribute, or validation that tags cannot give.

Risk: tags are free text. Mitigation: seed creates the five tags; the pipeline counts opportunities with no or several category tags (data-quality measure).

## R2. Contract start date

**Decision**: Add an optional custom date field `x_contract_start` on `crm.lead`, created by the seed script through the Odoo API (`ir.model.fields`, a data change, not a module). The extract requests it only when `fields_get` lists it. The pipeline uses it as the start date and falls back to the close date (`date_closed`) when it is empty, recording which one was used (`start_date_source`).

**Rationale**: The brief says contracts start on the close date, but the spec also asks for a start date field (FR-003), and "won in May, starts in July" is common. Standard `crm.lead` has no suitable field: `date_deadline` means expected close.

**Alternatives**: close date only (no schema change, cannot model a later start); a second reserved tag holding a date (text parsing, violates FR-003); description text (same).

Open point: creating a field through the API needs an admin key and, on some Odoo editions, developer mode. The plan (Design Decision 2) commits to creating it via the seed so SC-003 holds for the sample data; dropping `x_contract_start` in a real-world Odoo without that field is tolerated by the extract (the close-date fallback keeps the pipeline working), at the cost of leaving SC-003 unmet in that environment.

## R3. Where B2B units enter the forecast

**Decision**: Additive line after the model. `forecast_total = forecast_units + b2b_units`. The retail models are not retrained with a B2B feature.

**Rationale**: History contains no contract volumes (sales are retail only), so a model feature would always be zero in training and learn nothing. An additive line keeps `forecast_units`, `forecast_p10` and `forecast_p90` unchanged (FR-013) and avoids double counting. The spec assumption already says this.

**Consequence for the backtest (FR-008, FR-009)**: "with B2B" is retail forecast plus the known B2B units for the 28 backtest days; "without" is retail only. For stores with no contract both are identical, so SC-002 holds by construction and the test proves it. For stores with contracts, actuals in the sample data do not contain contract purchases, so adding units will look worse there; that is reported per group, not gated. Say so in the README.

**Alternatives**: a model feature (no signal, see above); scaling the retail forecast by contract share (hides the separate line).

## R4. Category units to product units

The forecast table is per store and product, a contract is per store and category.

**Decision**: Keep the B2B line at store x category x day in a new table `gold_b2b_known_units`, and in `gold_demand_forecast` add `b2b_units` per store x product by splitting the category units by each product's share of that store's units in the category over the last 90 days of history (chain-wide share if the store has none). Rows sum back to the category figure.

**Rationale**: Dashboards and Genie read per product; the manager reads per category. Splitting by recent mix is simple and explainable.

**Alternatives**: category-level rows only (breaks the existing grain); equal split (ignores mix).

## R5. Average price of a category

**Decision**: Units-weighted average net price per category over the last 90 days of sales: `SUM(net_revenue) / SUM(units_sold)` from `gold_daily_sales`, chain-wide. Falls back to the mean list `unit_price` of the category's products when there is no recent sales row. A category with neither is an exception.

**Rationale**: The brief says "average price of the contract's category"; revenue/units reflects discounts. Chain-wide avoids tiny store samples.

## R6. Days in month and mid-month start

**Decision**: `daily_units = monthly_value / avg_price / days_in_month(day)`, applied to each day from the start date onward, no end. Each day uses its own month's length. Won, active (not archived) status only; lost or archived stops from the next run (the table is rebuilt each run).

## R7. Where the computation lives

**Decision**: Contract-to-daily-units logic in a pure function in `forecast_lib.py` (`b2b_daily_units`) so it is unit-tested locally with pandas, as the rest of the forecast is. The pipeline only exposes `gold_b2b_contracts` (one row per won contract with category, start date, value, usability flag and reason). The notebook reads it, calls the function and writes the forecast. This keeps SQL minimal and testable-by-hand (SC-004).

**Alternative**: a SQL materialized view generating the day grid; harder to unit test the average-price fallback and the product split.

## R8. Data-quality measure (FR-010, SC-006)

**Decision**: `gold_b2b_contracts.unusable_reason` is set by the SQL view with the reasons it can decide from its own columns (`no_store`, `no_category`, `no_start_date_and_no_close_date`, `non_positive_value`, `multiple_store_tags`, `multiple_category_tags`). `no_price` depends on the 90-day sales mix (R5) and is assigned later by the notebook; the non-blocking `start_date_fallback` reason (plan Design Decision 2) is also notebook-written. The summary table `gold_b2b_quality` (reason, count, run_id, created_at) is written by the notebook next to the forecast and includes every reason, blocking or not. Unusable contracts contribute zero.
