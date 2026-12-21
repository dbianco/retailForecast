-- Odoo CRM part of the same Lakeflow pipeline (add this file next to retail_pipeline.sql).
-- Source: JSON Lines files written by odoo/odoo_extract.py into /Volumes/workspace/retail_demo/raw/odoo/<model>/
-- Each extract holds the records changed since the previous one, so a record can appear in several files:
-- silver keeps the latest version of each record (highest write_date, then latest extract).
-- Odoo stores datetimes in UTC.

-- ============ BRONZE: every extracted record version ============

CREATE OR REFRESH STREAMING TABLE bronze_odoo_crm_lead
COMMENT 'Raw Odoo crm.lead (opportunities) record versions, as extracted through the JSON-2 API'
AS SELECT *, _metadata.file_path AS source_file
FROM STREAM read_files(
  '/Volumes/workspace/retail_demo/raw/odoo/crm_lead/',
  format => 'json',
  schemaHints => 'id BIGINT, partner_id BIGINT, team_id BIGINT, user_id BIGINT, stage_id BIGINT, lost_reason_id BIGINT, tag_ids ARRAY<BIGINT>, expected_revenue DOUBLE, probability DOUBLE, active BOOLEAN'
);

CREATE OR REFRESH STREAMING TABLE bronze_odoo_res_partner
COMMENT 'Raw Odoo res.partner (business customers) record versions'
AS SELECT *, _metadata.file_path AS source_file
FROM STREAM read_files(
  '/Volumes/workspace/retail_demo/raw/odoo/res_partner/',
  format => 'json',
  schemaHints => 'id BIGINT, country_id BIGINT, category_id ARRAY<BIGINT>, active BOOLEAN'
);

CREATE OR REFRESH MATERIALIZED VIEW bronze_odoo_ids AS
SELECT model, ids, CAST(captured AS TIMESTAMP) AS captured
FROM read_files(
  '/Volumes/workspace/retail_demo/raw/odoo/ids/',
  format => 'json', schema => 'model STRING, ids ARRAY<BIGINT>, captured STRING',
  mode => 'FAILFAST'
);

CREATE OR REFRESH MATERIALIZED VIEW deleted_crm_records AS
WITH seen AS (
  SELECT 'crm.lead' AS model, id, MIN(CAST(_extracted_at AS TIMESTAMP)) AS first_seen
  FROM bronze_odoo_crm_lead GROUP BY id
  UNION ALL
  SELECT 'res.partner', id, MIN(CAST(_extracted_at AS TIMESTAMP))
  FROM bronze_odoo_res_partner GROUP BY id
), observations AS (
  SELECT s.model, s.id AS record_id, b.captured, array_contains(b.ids, s.id) AS present
  FROM seen s JOIN bronze_odoo_ids b ON s.model = b.model AND b.captured >= s.first_seen
  WHERE b.ids IS NOT NULL
)
SELECT
  model, record_id, MIN(CASE WHEN NOT present THEN captured END) AS detected_at,
  NOT max_by(present, captured) AS currently_deleted
FROM observations GROUP BY model, record_id HAVING count_if(NOT present) > 0;

-- ============ SILVER: current version, typed ============

CREATE OR REFRESH MATERIALIZED VIEW silver_crm_opportunities (
  CONSTRAINT revenue_not_negative EXPECT (expected_revenue >= 0) ON VIOLATION DROP ROW,
  CONSTRAINT has_customer EXPECT (customer_id IS NOT NULL)
)
COMMENT 'Current state of each Odoo opportunity. expected_revenue = expected monthly contract value in USD'
AS SELECT
  id AS opportunity_id,
  name AS opportunity_name,
  type,
  partner_id AS customer_id,
  partner_id_name AS customer_name,
  team_id_name AS team_name,
  user_id_name AS salesperson,
  stage_id_name AS stage,
  tag_ids,
  expected_revenue,
  probability,
  won_status AS status,
  active,
  lost_reason_id_name AS lost_reason,
  CAST(date_open AS TIMESTAMP) AS opened_at,
  CAST(date_deadline AS DATE) AS expected_close_date,
  CAST(date_closed AS TIMESTAMP) AS closed_at,
  CAST(write_date AS TIMESTAMP) AS odoo_write_date
FROM bronze_odoo_crm_lead AS raw
WHERE
  NOT EXISTS (
    SELECT 1 FROM deleted_crm_records AS gone
    WHERE gone.model = 'crm.lead' AND gone.record_id = raw.id AND gone.currently_deleted
  )
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY CAST(write_date AS TIMESTAMP) DESC, _extracted_at DESC) = 1;

CREATE OR REFRESH MATERIALIZED VIEW dim_crm_tag
COMMENT 'Odoo CRM tags. Tags named "S04 Nueva Cordoba" link an opportunity to the store that serves it'
AS SELECT
  id AS tag_id,
  name AS tag_name,
  NULLIF(regexp_extract(name, '^(S[0-9]{2}) ', 1), '') AS store_id
FROM read_files('/Volumes/workspace/retail_demo/raw/odoo/crm_tag/', format => 'json')
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY write_date DESC, _extracted_at DESC) = 1;

CREATE OR REFRESH MATERIALIZED VIEW dim_crm_industry
COMMENT 'Odoo contact tags used as the customer industry (Restaurant, Hotel, Cafe...)'
AS SELECT id AS industry_id, name AS industry
FROM read_files('/Volumes/workspace/retail_demo/raw/odoo/res_partner_category/', format => 'json')
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY write_date DESC, _extracted_at DESC) = 1;

CREATE OR REFRESH MATERIALIZED VIEW dim_crm_customer (
  customer_id BIGINT, customer_name STRING, city STRING,
  email STRING MASK workspace.retail_demo.email_mask,
  country STRING, industry STRING, active BOOLEAN
)
COMMENT 'Business customers from Odoo (companies), current version, with industry'
AS WITH latest AS (
  SELECT *
  FROM bronze_odoo_res_partner AS raw
  WHERE
    NOT EXISTS (
      SELECT 1 FROM deleted_crm_records AS gone
      WHERE gone.model = 'res.partner' AND gone.record_id = raw.id AND gone.currently_deleted
    )
  QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY CAST(write_date AS TIMESTAMP) DESC, _extracted_at DESC) = 1
)
SELECT
  l.id AS customer_id,
  l.name AS customer_name,
  l.city,
  l.email,
  l.country_id_name AS country,
  i.industry,
  l.active
FROM latest l
LEFT JOIN dim_crm_industry i ON i.industry_id = try_element_at(l.category_id, 1);

-- ============ GOLD: CRM joined with the retail model ============

CREATE OR REFRESH MATERIALIZED VIEW gold_crm_opportunities
COMMENT 'B2B opportunities from Odoo CRM with customer industry and the store and region that serve them. Amounts are expected monthly contract values in USD'
WITH ROW FILTER workspace.retail_demo.region_allowed ON (region)
AS WITH opportunity_store AS (
  SELECT
    x.opportunity_id, MIN(t.store_id) AS store_id,
    MAX(CASE WHEN t.tag_name LIKE 'Category: %' THEN substring(t.tag_name, 11) END) AS contract_category
  FROM (SELECT opportunity_id, explode(tag_ids) AS tag_id FROM silver_crm_opportunities) x
  JOIN dim_crm_tag t ON t.tag_id = x.tag_id

  GROUP BY x.opportunity_id
)
SELECT
  o.opportunity_id,
  o.opportunity_name,
  COALESCE(os.contract_category, NULLIF(regexp_extract(o.opportunity_name, ': (.+) monthly supply$', 1), '')) AS contract_category,
  o.customer_id,
  o.customer_name,
  c.industry,
  os.store_id,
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
  o.lost_reason
FROM silver_crm_opportunities o
LEFT JOIN opportunity_store os ON o.opportunity_id = os.opportunity_id
LEFT JOIN dim_store st ON os.store_id = st.store_id
LEFT JOIN dim_crm_customer c ON o.customer_id = c.customer_id
WHERE o.type = 'opportunity';

CREATE OR REFRESH MATERIALIZED VIEW gold_store_b2b_monthly
COMMENT 'Per store and month: retail revenue from the point of sale next to B2B contracts won and lost in Odoo CRM'
WITH ROW FILTER workspace.retail_demo.region_allowed ON (region)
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

CREATE OR REFRESH MATERIALIZED VIEW gold_customer_health AS
WITH signals AS (
  SELECT
    customer_id,
    sum(IF(status = 'won' AND closed_date BETWEEN date_sub(current_date(), 89) AND current_date(), expected_revenue, 0)) AS won_90,
    sum(IF(status = 'pending', expected_revenue, 0)) AS open_value,
    datediff(current_date(), max(IF(status = 'won', closed_date, NULL))) AS days_since_win,
    coalesce(avg(IF(status IN ('won', 'lost') AND datediff(current_date(), closed_date) BETWEEN 0 AND 89, IF(status = 'won', 1, 0), NULL)), 0)
    - coalesce(avg(IF(status IN ('won', 'lost') AND datediff(current_date(), closed_date) BETWEEN 90 AND 179, IF(status = 'won', 1, 0), NULL)), 0) AS trend
  FROM gold_crm_opportunities
  WHERE customer_id IS NOT NULL
  GROUP BY customer_id
), scored AS (
  SELECT
    *, IF(won_90 > 0, 35, 0) + IF(open_value > 0, 25, 0)
    + IF(days_since_win <= 30, 20, 0) + IF(trend > 0, 20, 0) AS score
  FROM signals
)
SELECT *, CASE WHEN score >= 70 THEN 'high' WHEN score >= 30 THEN 'medium' ELSE 'low' END AS health
FROM scored;
