-- Odoo CRM part of the same Lakeflow pipeline (add this file next to retail_pipeline.sql).
-- Source: JSON Lines files written by odoo/odoo_extract.py into /Volumes/${catalog}/${schema}/raw/odoo/<model>/
-- Each extract holds the records changed since the previous one, so a record can appear in several files:
-- silver keeps the latest version of each record (highest write_date, then latest extract).
-- Odoo stores datetimes in UTC.
-- Row filters and the email mask (F7) name functions that src/05_access_control.sql must create before the pipeline runs.

-- ============ BRONZE: every extracted record version ============

CREATE OR REFRESH STREAMING TABLE bronze_odoo_crm_lead
COMMENT 'Raw Odoo crm.lead (opportunities) record versions, as extracted through the JSON-2 API'
AS SELECT *, _metadata.file_path AS source_file
FROM STREAM read_files(
  '/Volumes/${catalog}/${schema}/raw/odoo/crm_lead/',
  format => 'json',
  schemaHints => 'id BIGINT, partner_id BIGINT, team_id BIGINT, user_id BIGINT, stage_id BIGINT, lost_reason_id BIGINT, tag_ids ARRAY<BIGINT>, expected_revenue DOUBLE, probability DOUBLE, active BOOLEAN, x_contract_start STRING, description STRING'
);

CREATE OR REFRESH STREAMING TABLE bronze_odoo_res_partner
COMMENT 'Raw Odoo res.partner (business customers) record versions'
AS SELECT *, _metadata.file_path AS source_file
FROM STREAM read_files(
  '/Volumes/${catalog}/${schema}/raw/odoo/res_partner/',
  format => 'json',
  schemaHints => 'id BIGINT, email STRING, country_id BIGINT, category_id ARRAY<BIGINT>, active BOOLEAN'
);

CREATE OR REFRESH STREAMING TABLE bronze_odoo_id_snapshots
COMMENT 'Id snapshots written by the odoo_extract.py reconcile mode: every id that existed in Odoo (archived included) at snapshot_at. Full history, and a row with a null id marks an empty kind'
AS SELECT
  id,
  model,
  CAST(snapshot_at AS TIMESTAMP) AS snapshot_at,
  _metadata.file_path AS source_file
FROM STREAM read_files(
  '/Volumes/workspace/retail_demo/raw/odoo/ids_*/',
  format => 'json',
  schemaHints => 'id BIGINT, model STRING, snapshot_at STRING'
);

-- The newest snapshot of each model decides which ids still exist. A model without snapshots has no row, so nothing is removed.
CREATE OR REFRESH MATERIALIZED VIEW crm_latest_snapshot
COMMENT 'Capture time of the latest id snapshot per Odoo model'
AS SELECT model, MAX(snapshot_at) AS snapshot_at
FROM bronze_odoo_id_snapshots
GROUP BY model;

-- ============ SILVER: current version, typed ============
-- Records hard-deleted in Odoo are dropped here: a row stays when its model has no snapshot yet, when it was created after the
-- latest snapshot, or when its id is in that snapshot. Archived records are in the snapshot, so they stay.

CREATE OR REFRESH MATERIALIZED VIEW silver_crm_opportunities (
  CONSTRAINT revenue_not_negative EXPECT (expected_revenue >= 0) ON VIOLATION DROP ROW,
  CONSTRAINT has_customer EXPECT (customer_id IS NOT NULL)
)
COMMENT 'Current state of each Odoo opportunity. expected_revenue = expected monthly contract value in USD'
AS SELECT
  b.id AS opportunity_id,
  b.name AS opportunity_name,
  b.type,
  b.partner_id AS customer_id,
  b.partner_id_name AS customer_name,
  b.team_id_name AS team_name,
  b.user_id_name AS salesperson,
  b.stage_id_name AS stage,
  b.tag_ids,
  b.expected_revenue,
  b.probability,
  b.won_status AS status,
  b.active,
  b.lost_reason_id_name AS lost_reason,
  -- F16: the HTML description as plain text, NULL when blank. It stays in silver: no gold table holds it.
  NULLIF(TRIM(regexp_replace(
    replace(replace(replace(replace(replace(replace(replace(replace(
      regexp_replace(b.description, '<[^>]*>', ' '),
      concat('&nbsp', chr(59)), ' '), chr(160), ' '), concat('&lt', chr(59)), '<'), concat('&gt', chr(59)), '>'),
      concat('&quot', chr(59)), '"'), concat('&#39', chr(59)), chr(39)), concat('&apos', chr(59)), chr(39)),
      concat('&amp', chr(59)), '&'),
    '[ \t\r\n]+', ' ')), '') AS description_text,
  CAST(b.x_contract_start AS DATE) AS contract_start_date,   -- optional custom field; NULL when absent
  CAST(b.date_open AS TIMESTAMP) AS opened_at,
  CAST(b.date_deadline AS DATE) AS expected_close_date,
  CAST(b.date_closed AS TIMESTAMP) AS closed_at,
  CAST(b.write_date AS TIMESTAMP) AS odoo_write_date
FROM bronze_odoo_crm_lead b
LEFT JOIN crm_latest_snapshot ls ON ls.model = 'crm.lead'
LEFT JOIN bronze_odoo_id_snapshots si ON si.model = ls.model AND si.snapshot_at = ls.snapshot_at AND si.id = b.id
WHERE ls.model IS NULL OR CAST(b.create_date AS TIMESTAMP) > ls.snapshot_at OR si.id IS NOT NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY b.id ORDER BY CAST(b.write_date AS TIMESTAMP) DESC, b._extracted_at DESC) = 1;

CREATE OR REFRESH MATERIALIZED VIEW dim_crm_tag
COMMENT 'Odoo CRM tags. Tags named "S04 Nueva Cordoba" link an opportunity to the store that serves it. Tags named "Cat: Dairy" give its product category'
AS SELECT
  id AS tag_id,
  name AS tag_name,
  NULLIF(regexp_extract(name, '^(S[0-9]{2}) ', 1), '') AS store_id,
  NULLIF(TRIM(regexp_extract(name, '^Cat: (.+)$', 1)), '') AS category
FROM read_files('/Volumes/${catalog}/${schema}/raw/odoo/crm_tag/', format => 'json')
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY write_date DESC, _extracted_at DESC) = 1;

CREATE OR REFRESH MATERIALIZED VIEW dim_crm_industry
COMMENT 'Odoo contact tags used as the customer industry (Restaurant, Hotel, Cafe...). Health tags are not industries'
AS SELECT industry_id, industry
FROM (
  SELECT id AS industry_id, name AS industry
  FROM read_files('/Volumes/${catalog}/${schema}/raw/odoo/res_partner_category/', format => 'json')
  QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY write_date DESC, _extracted_at DESC) = 1
) latest_category
WHERE industry NOT IN ('Health: high', 'Health: medium', 'Health: low');   -- written back by odoo/odoo_writeback.py (F10)

CREATE OR REFRESH MATERIALIZED VIEW dim_crm_customer (
  customer_id BIGINT,
  customer_name STRING,
  city STRING,
  country STRING,
  industry STRING,
  active BOOLEAN,
  email STRING MASK ${catalog}.${schema}.retail_mask_email,
  regions ARRAY<STRING>
)
COMMENT 'Business customers from Odoo (companies), current version, with industry, email and the regions of their opportunities'
WITH ROW FILTER ${catalog}.${schema}.retail_can_see_any_region ON (regions)
AS WITH health_tags AS (
  -- Ids of the health tags (F10). They sort before most industry names, so they are removed before the first tag is taken
  SELECT collect_set(id) AS ids
  FROM (
    SELECT id, name
    FROM read_files('/Volumes/${catalog}/${schema}/raw/odoo/res_partner_category/', format => 'json')
    QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY write_date DESC, _extracted_at DESC) = 1
  ) latest_category
  WHERE name IN ('Health: high', 'Health: medium', 'Health: low')
),
latest AS (
  SELECT b.*, array_except(b.category_id, h.ids) AS industry_tag_ids
  FROM bronze_odoo_res_partner b
  CROSS JOIN health_tags h
  LEFT JOIN crm_latest_snapshot ls ON ls.model = 'res.partner'
  LEFT JOIN bronze_odoo_id_snapshots si ON si.model = ls.model AND si.snapshot_at = ls.snapshot_at AND si.id = b.id
  WHERE ls.model IS NULL OR CAST(b.create_date AS TIMESTAMP) > ls.snapshot_at OR si.id IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (PARTITION BY b.id ORDER BY CAST(b.write_date AS TIMESTAMP) DESC, b._extracted_at DESC) = 1
),
opportunity_store AS (
  -- The same store-tag rule as gold_crm_opportunities (which reads this table, so it cannot be read here)
  SELECT x.opportunity_id, x.customer_id, MIN(t.store_id) AS store_id
  FROM (
    SELECT opportunity_id, customer_id, explode(tag_ids) AS tag_id
    FROM silver_crm_opportunities
    WHERE type = 'opportunity'
  ) x
  JOIN dim_crm_tag t ON t.tag_id = x.tag_id
  WHERE t.store_id IS NOT NULL
  GROUP BY x.opportunity_id, x.customer_id
),
customer_regions AS (
  SELECT os.customer_id, array_sort(collect_set(st.region)) AS regions
  FROM opportunity_store os
  JOIN dim_store st ON os.store_id = st.store_id
  GROUP BY os.customer_id
)
SELECT
  l.id AS customer_id,
  l.name AS customer_name,
  l.city,
  l.country_id_name AS country,
  i.industry,
  l.active,
  l.email,
  COALESCE(r.regions, array()) AS regions
FROM latest l
LEFT JOIN dim_crm_industry i ON i.industry_id = try_element_at(l.industry_tag_ids, 1)
LEFT JOIN customer_regions r ON r.customer_id = l.id;

-- ============ GOLD: customer health score (F10) ============
-- One row per company with at least one opportunity, written back to Odoo as a contact tag by odoo/odoo_writeback.py.
-- One point for each of: won value in the recent window, open pipeline, a recent win rate equal to or above the previous one
-- (both known, at least one above 0%), and a recent enough last won deal. Amounts are expected monthly contract values in USD
-- and are never added to retail revenue. A row holds the company's totals over all regions; the filter decides who sees it.

CREATE OR REFRESH MATERIALIZED VIEW gold_customer_health
COMMENT 'Health level (high, medium, low = at risk) per company with opportunities, with the figures that produce it. Amounts are expected monthly contract values in USD'
WITH ROW FILTER ${catalog}.${schema}.retail_can_see_any_region ON (regions)
AS WITH params AS (
  -- Every window and limit of the rule
  SELECT
    90 AS won_value_days,          -- won value counts opportunities closed this many days back
    180 AS rate_window_days,       -- length of the recent and of the previous win rate window
    180 AS last_won_max_days,      -- "won recently" means at most this many days ago
    3 AS high_points,
    2 AS medium_points
),
opportunities AS (
  SELECT customer_id, status, active, expected_revenue, opened_at, closed_at
  FROM silver_crm_opportunities
  WHERE type = 'opportunity'
),
reference AS (
  -- The latest opening or closing among all opportunities, so unchanged data gives unchanged scores
  SELECT CAST(GREATEST(MAX(opened_at), MAX(closed_at)) AS DATE) AS as_of_date
  FROM opportunities
),
dated AS (
  SELECT
    o.*,
    r.as_of_date,
    DATEDIFF(CAST(r.as_of_date AS DATE), CAST(o.closed_at AS DATE)) AS days_since_closed
  FROM opportunities o
  CROSS JOIN reference r
),
figures AS (
  SELECT
    d.customer_id,
    d.as_of_date,
    COALESCE(SUM(CASE WHEN d.status = 'won' AND d.days_since_closed < p.won_value_days THEN d.expected_revenue END), 0)
      AS won_value_90d,
    COALESCE(SUM(CASE WHEN d.status = 'pending' AND d.active THEN d.expected_revenue END), 0) AS open_pipeline_value,
    COUNT_IF(d.status = 'won' AND d.days_since_closed < p.rate_window_days) AS won_recent,
    COUNT_IF(d.status IN ('won', 'lost') AND d.days_since_closed < p.rate_window_days) AS decided_recent,
    COUNT_IF(d.status = 'won' AND d.days_since_closed >= p.rate_window_days
             AND d.days_since_closed < 2 * p.rate_window_days) AS won_previous,
    COUNT_IF(d.status IN ('won', 'lost') AND d.days_since_closed >= p.rate_window_days
             AND d.days_since_closed < 2 * p.rate_window_days) AS decided_previous,
    MIN(CASE WHEN d.status = 'won' THEN d.days_since_closed END) AS days_since_last_won
  FROM dated d
  CROSS JOIN params p
  GROUP BY d.customer_id, d.as_of_date
),
rates AS (
  SELECT
    f.*,
    f.won_recent / NULLIF(f.decided_recent, 0) AS win_rate_recent,
    f.won_previous / NULLIF(f.decided_previous, 0) AS win_rate_previous
  FROM figures f
),
pointed AS (
  SELECT
    r.*,
    CAST(
      CASE WHEN r.won_value_90d > 0 THEN 1 ELSE 0 END
      + CASE WHEN r.open_pipeline_value > 0 THEN 1 ELSE 0 END
      -- A recent rate of 0% never earns the point: 0% against 0% is not a good sign
      + CASE WHEN r.win_rate_recent >= r.win_rate_previous AND r.win_rate_recent > 0 THEN 1 ELSE 0 END
      + CASE WHEN r.days_since_last_won <= p.last_won_max_days THEN 1 ELSE 0 END
      AS INT) AS points
  FROM rates r
  CROSS JOIN params p
)
SELECT
  c.customer_id,
  c.customer_name,
  s.won_value_90d,
  s.open_pipeline_value,
  s.win_rate_recent,
  s.win_rate_previous,
  CASE
    WHEN s.win_rate_recent IS NULL OR s.win_rate_previous IS NULL THEN 'unknown'
    WHEN s.win_rate_recent > s.win_rate_previous THEN 'up'
    WHEN s.win_rate_recent < s.win_rate_previous THEN 'down'
    ELSE 'flat'
  END AS win_rate_trend,
  CAST(s.days_since_last_won AS INT) AS days_since_last_won,
  s.points,
  CASE
    WHEN s.points >= p.high_points THEN 'high'
    WHEN s.points >= p.medium_points THEN 'medium'
    ELSE 'low'
  END AS health_level,
  s.as_of_date,
  c.regions
FROM pointed s
JOIN dim_crm_customer c ON c.customer_id = s.customer_id
CROSS JOIN params p;

-- ============ GOLD: CRM joined with the retail model ============

CREATE OR REFRESH MATERIALIZED VIEW gold_crm_opportunities
COMMENT 'B2B opportunities from Odoo CRM with customer industry and the store and region that serve them. Amounts are expected monthly contract values in USD'
WITH ROW FILTER ${catalog}.${schema}.retail_can_see_region ON (region)
AS WITH opportunity_store AS (
  -- An opportunity should carry one store tag. With several, MIN picks the first alphabetically (deterministic
  -- but arbitrary), so store_tag_count lets consumers see and exclude those rows instead of trusting the pick.
  SELECT x.opportunity_id, MIN(t.store_id) AS store_id, COUNT(DISTINCT t.store_id) AS store_tag_count
  FROM (SELECT opportunity_id, explode(tag_ids) AS tag_id FROM silver_crm_opportunities) x
  JOIN dim_crm_tag t ON t.tag_id = x.tag_id
  WHERE t.store_id IS NOT NULL
  GROUP BY x.opportunity_id
),
opportunity_category AS (
  -- The product category comes from a "Cat: <name>" tag, never from the opportunity name. Same rule as the store tag.
  SELECT x.opportunity_id, MIN(t.category) AS category, COUNT(DISTINCT t.category) AS category_tag_count
  FROM (SELECT opportunity_id, explode(tag_ids) AS tag_id FROM silver_crm_opportunities) x
  JOIN dim_crm_tag t ON t.tag_id = x.tag_id
  WHERE t.category IS NOT NULL
  GROUP BY x.opportunity_id
)
SELECT
  o.opportunity_id,
  o.opportunity_name,
  o.customer_id,
  o.customer_name,
  c.industry,
  os.store_id,
  COALESCE(os.store_tag_count, 0) AS store_tag_count,
  COALESCE(os.store_tag_count, 0) > 1 AS has_multiple_store_tags,   -- store_id is then an arbitrary pick among them
  st.store_name,
  st.region,
  o.team_name,
  o.salesperson,
  o.stage,
  o.status,                                   -- won, lost or pending (open)
  o.expected_revenue,
  o.probability,
  ROUND(o.expected_revenue * o.probability / 100, 2) AS weighted_revenue,
  CAST(o.opened_at AS DATE) AS opened_date,
  o.expected_close_date,
  CAST(o.closed_at AS DATE) AS closed_date,
  DATEDIFF(CAST(o.closed_at AS DATE), CAST(o.opened_at AS DATE)) AS days_to_close,
  o.lost_reason,
  oc.category,                                 -- from the Cat: tag; arbitrary pick among several, see category_tag_count
  COALESCE(oc.category_tag_count, 0) AS category_tag_count,
  o.contract_start_date                        -- NULL when the Odoo field is empty
FROM silver_crm_opportunities o
LEFT JOIN opportunity_store os ON o.opportunity_id = os.opportunity_id
LEFT JOIN opportunity_category oc ON o.opportunity_id = oc.opportunity_id
LEFT JOIN dim_store st ON os.store_id = st.store_id
LEFT JOIN dim_crm_customer c ON o.customer_id = c.customer_id
WHERE o.type = 'opportunity';

CREATE OR REFRESH MATERIALIZED VIEW gold_store_b2b_monthly
COMMENT 'Per store and month: retail revenue from the point of sale next to B2B contracts won and lost in Odoo CRM'
WITH ROW FILTER ${catalog}.${schema}.retail_can_see_region ON (region)
AS WITH retail AS (
  SELECT store_id, CAST(DATE_TRUNC('MONTH', sale_date) AS DATE) AS month, SUM(net_revenue) AS retail_revenue
  FROM gold_daily_sales
  GROUP BY ALL
),
b2b AS (
  SELECT
    store_id,
    CAST(DATE_TRUNC('MONTH', closed_date) AS DATE) AS month,
    COUNT_IF(status = 'won') AS b2b_deals_won,
    COUNT_IF(status = 'lost') AS b2b_deals_lost,
    SUM(CASE WHEN status = 'won' THEN expected_revenue ELSE 0 END) AS b2b_new_monthly_contract_value
  FROM gold_crm_opportunities
  WHERE closed_date IS NOT NULL AND store_id IS NOT NULL
  GROUP BY ALL
)
SELECT
  r.store_id,
  st.store_name,
  st.region,
  r.month,
  ROUND(r.retail_revenue, 2) AS retail_revenue,
  COALESCE(b.b2b_deals_won, 0) AS b2b_deals_won,
  COALESCE(b.b2b_deals_lost, 0) AS b2b_deals_lost,
  COALESCE(b.b2b_new_monthly_contract_value, 0) AS b2b_new_monthly_contract_value,
  b.b2b_deals_won / NULLIF(b.b2b_deals_won + b.b2b_deals_lost, 0) AS b2b_win_rate
FROM retail r
JOIN dim_store st ON r.store_id = st.store_id
LEFT JOIN b2b b ON r.store_id = b.store_id AND r.month = b.month;

-- ============ GOLD: won B2B contracts as known future demand ============
-- One row per won, active opportunity. Only reasons decidable from these columns are set here; the notebook adds no_price
-- (needs the 90-day sales mix) and the non-blocking start_date_fallback. expected_revenue is a monthly contract value in USD
-- and is never summed with retail revenue.

CREATE OR REFRESH MATERIALIZED VIEW gold_b2b_contracts
COMMENT 'Won and active B2B contracts with store, category, monthly value and start date (the close date when the start field is empty). usable = false rows carry the reason and never produce forecast units'
WITH ROW FILTER ${catalog}.${schema}.retail_can_see_region ON (region)
AS SELECT
  opportunity_id,
  customer_id,
  store_id,
  region,
  category,
  expected_revenue AS monthly_value,
  closed_date,
  COALESCE(contract_start_date, closed_date) AS start_date,
  CASE WHEN contract_start_date IS NOT NULL THEN 'field' ELSE 'close_date' END AS start_date_source,
  unusable_reason IS NULL AS usable,
  unusable_reason
FROM (
  SELECT
    g.*,
    CASE
      WHEN g.store_tag_count > 1 THEN 'multiple_store_tags'
      WHEN g.store_id IS NULL THEN 'no_store'
      WHEN g.category_tag_count > 1 THEN 'multiple_category_tags'
      WHEN g.category IS NULL THEN 'no_category'
      WHEN COALESCE(g.expected_revenue, 0) <= 0 THEN 'non_positive_value'
      WHEN g.contract_start_date IS NULL AND g.closed_date IS NULL THEN 'no_start_date_and_no_close_date'
    END AS unusable_reason
  FROM gold_crm_opportunities g
  JOIN silver_crm_opportunities s ON s.opportunity_id = g.opportunity_id
  WHERE g.status = 'won' AND s.active
) c;

-- ============ GOLD: audit of records deleted in Odoo ============
-- Derived from the snapshot history and the bronze extracts only (no state), so a refresh never duplicates a row and the first
-- detection date survives a restore. A record is "missing in snapshot S" when it was known before S (create_date, or the first
-- snapshot that listed it) and S does not list it. first_detected_at is the capture time of the first such snapshot.

CREATE OR REFRESH MATERIALIZED VIEW gold_crm_deleted_records
COMMENT 'Odoo opportunities and companies deleted in Odoo (never archived ones): first detection time and current status (deleted, or restored when the id came back)'
AS WITH first_listed AS (
  SELECT model, id AS record_id, MIN(snapshot_at) AS first_listed_at, MAX(snapshot_at) AS last_seen_present_at
  FROM bronze_odoo_id_snapshots
  WHERE id IS NOT NULL
  GROUP BY model, id
),
created AS (
  SELECT 'crm.lead' AS model, id AS record_id, MIN(CAST(create_date AS TIMESTAMP)) AS created_at
  FROM bronze_odoo_crm_lead
  GROUP BY id
  UNION ALL
  SELECT 'res.partner' AS model, id AS record_id, MIN(CAST(create_date AS TIMESTAMP)) AS created_at
  FROM bronze_odoo_res_partner
  GROUP BY id
),
known AS (
  SELECT
    COALESCE(f.model, c.model) AS model,
    COALESCE(f.record_id, c.record_id) AS record_id,
    LEAST(c.created_at, f.first_listed_at) AS known_since,
    f.last_seen_present_at
  FROM first_listed f
  FULL OUTER JOIN created c ON c.model = f.model AND c.record_id = f.record_id
),
snapshots AS (
  SELECT DISTINCT model, snapshot_at FROM bronze_odoo_id_snapshots
),
missing AS (
  SELECT k.model, k.record_id, s.snapshot_at
  FROM known k
  JOIN snapshots s ON s.model = k.model
  LEFT JOIN bronze_odoo_id_snapshots i ON i.model = s.model AND i.snapshot_at = s.snapshot_at AND i.id = k.record_id
  WHERE i.id IS NULL AND k.known_since <= s.snapshot_at
)
SELECT
  k.model,
  k.record_id,
  MIN(m.snapshot_at) AS first_detected_at,
  CAST(MIN(m.snapshot_at) AS DATE) AS first_detected_date,
  CASE WHEN MAX(m.snapshot_at) = l.snapshot_at THEN 'deleted' ELSE 'restored' END AS status,
  k.last_seen_present_at
FROM known k
JOIN missing m ON m.model = k.model AND m.record_id = k.record_id
JOIN crm_latest_snapshot l ON l.model = k.model
GROUP BY k.model, k.record_id, l.snapshot_at, k.last_seen_present_at;
