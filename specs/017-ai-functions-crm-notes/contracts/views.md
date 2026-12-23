# Contract: views and dashboard datasets

## Input views (no grant; read by the fill and by the display views)

- `v_crm_sentiment_input`: `opportunity_id`, `region`, `input_text` (first 4,000 characters of `description_text`),
  `content_hash`. One row per opportunity of `gold_crm_opportunities` that has a text.
- `v_crm_digest_input`: `week_start`, `region`, `input_text`, `input_hash`, `customer_names`. One row per region that has
  at-risk customers (`health_level = 'low'`), at most five, ordered by points ascending, open pipeline descending,
  customer id (FR-009). Each line holds only name, points, open pipeline value, recent won value, win rate trend and days
  since the last win. A customer with no region is in no row.

## `gold_opportunity_sentiment` (granted to `account users`, both modes)

`opportunity_id`, `opportunity_name`, `customer_name`, `region`, `stage`, `status`, `opened_date`, `sentiment`.
One row per opportunity, `WHERE retail_can_see_region(region)`. `sentiment` comes from the cache row matching id, current
`content_hash` and current `model_pin`, else `'no label'`. No description column.

## `gold_weekly_at_risk_digest` (granted to `account users`, both modes)

`region`, `state`, `week_start`, `message`, `customers`. One row per region of `dim_store` that the reader may see
(`retail_can_see_region`). In open access mode both views show every region to every user.

| `state` | When | `message` | `customers` |
| --- | --- | --- | --- |
| `digest` | cache row matches region, current week, `input_hash` and pin | the digest | covered names |
| `nothing_at_risk` | no row in `v_crm_digest_input` | `Nothing at risk.` | NULL |
| `not_available` | at-risk customers, no matching cache row | `No digest for this week yet.` | NULL |

## Dashboard datasets (page `b2b`, table widgets)

12. `crm_opportunity_sentiment`: the FR-025 columns, `ORDER BY opened_date DESC, opportunity_id`.
13. `crm_at_risk_digest`: `region`, `week_start`, `message`, `customers`, ordered by region. Widget title:
    "Weekly at-risk customers (company-wide figures)".
