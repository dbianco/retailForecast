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

-- ============ RECONCILIATION: id snapshots, approvals, settings ============
-- odoo_extract.py --reconcile writes one id snapshot per model (every id Odoo holds, archived included)
-- to /Volumes/workspace/retail_demo/raw/odoo_reconcile/snapshots/<model>/. A record that the deciding
-- snapshot no longer lists is removed from silver and the dimension (see crm_reconcile_snapshot_status).
-- Explicit schemas: Auto Loader never infers a schema from an empty folder (the generator creates them).

CREATE OR REFRESH STREAMING TABLE bronze_odoo_ids
COMMENT 'Raw Odoo id snapshots (one row per id plus one end row per snapshot), as written by odoo_extract.py --reconcile. source_modified_at is the upload time of the file'
AS SELECT
  row_type,
  snapshot_id,
  model,
  started_at,
  expected_count,
  actual_count,
  id,
  _extracted_at,
  _metadata.file_path AS source_file,
  _metadata.file_modification_time AS source_modified_at,
  current_timestamp() AS _ingested_at
FROM STREAM read_files(
  '/Volumes/workspace/retail_demo/raw/odoo_reconcile/snapshots/',
  format => 'json',
  schema => 'row_type STRING, snapshot_id STRING, model STRING, started_at STRING, expected_count BIGINT, actual_count BIGINT, id BIGINT, _extracted_at STRING'
);

CREATE OR REFRESH STREAMING TABLE bronze_odoo_snapshot_approvals
COMMENT 'Operator approvals of held-back id snapshots (odoo_extract.py --approve-snapshot). Append-only: an approval is never withdrawn and its file is never overwritten. source_modified_at is the upload time of the file'
AS SELECT
  snapshot_id,
  model,
  approved_at,
  approved_by,
  reason,
  _metadata.file_path AS source_file,
  _metadata.file_modification_time AS source_modified_at
FROM STREAM read_files(
  '/Volumes/workspace/retail_demo/raw/odoo_reconcile/approvals/',
  format => 'json',
  schema => 'snapshot_id STRING, model STRING, approved_at STRING, approved_by STRING, reason STRING'
);

-- Versioned settings. Rows are only ever appended at the end of the VALUES list, never edited or removed.
-- To change a value, add a row whose effective_from is later than the deployment of the change: each
-- snapshot is judged with the row in force when it started, so a held-back snapshot is never released
-- by a settings change. A backdated row would re-judge snapshots that started after it.
CREATE OR REFRESH MATERIALIZED VIEW crm_reconcile_settings
COMMENT 'Deletion safeguards, one row per settings version: max_removal_share = largest share of ids a snapshot may drop before it is held back; clock_margin_minutes = records written less than this long before a snapshot started are never removed by it'
AS SELECT
  CAST(effective_from AS TIMESTAMP) AS effective_from,
  CAST(max_removal_share AS DECIMAL(5, 4)) AS max_removal_share,
  CAST(clock_margin_minutes AS INT) AS clock_margin_minutes
FROM (
  VALUES
    (TIMESTAMP '1970-01-01 00:00:00', 0.10, 10)
) AS s (effective_from, max_removal_share, clock_margin_minutes);

-- ============ LATEST VERSIONS (temporary views, not published) ============
-- Latest version of each record, archived and deleted records alike. Silver, the dimension and the
-- reconciliation views below all read these, so they agree on what "the current version" is.

CREATE TEMPORARY VIEW crm_lead_latest AS
SELECT *
FROM bronze_odoo_crm_lead
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY CAST(write_date AS TIMESTAMP) DESC, _extracted_at DESC) = 1;

CREATE TEMPORARY VIEW res_partner_latest AS
SELECT *
FROM bronze_odoo_res_partner
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY CAST(write_date AS TIMESTAMP) DESC, _extracted_at DESC) = 1;

-- ============ RECONCILIATION: which snapshot decides, and what it removes ============
-- Formulas: specs/003-detect-odoo-deletes/data-model.md §3.4-§5. Summary:
--   * a snapshot is complete only with exactly one distinct end row, consistent metadata, a YYYY-MM-DD HH:MM:SS
--     started_at and as many distinct ids as Odoo counted;
--   * a complete snapshot uploaded after a newer one of the same model is out of order and never decides;
--   * the threshold verdict uses only immutable evidence: ids the previous complete snapshot listed and this one
--     no longer lists, as a share of the previous snapshot's count (for a model's first snapshot: lakehouse records
--     whose earliest version predates started_at - margin and that it lacks, as a share of its own count);
--   * a snapshot over the threshold holds back itself and every later snapshot of its model until the operator
--     approves it or a later one (sticky hold);
--   * the deciding snapshot is the latest ordered complete snapshot that is not held back. It removes the records
--     whose latest version predates its started_at - margin, that it lacks and that no later complete snapshot lists.

-- R(m): every record the lakehouse holds for a reconciled model, with its latest and earliest known write date.
CREATE TEMPORARY VIEW crm_reconcile_records AS
SELECT
  'crm.lead' AS model,
  l.id AS record_id,
  CAST(l.write_date AS TIMESTAMP) AS latest_write,
  f.first_write,
  l.name AS record_name,
  l.expected_revenue,
  l.won_status
FROM crm_lead_latest AS l
INNER JOIN (
  SELECT
    id,
    MIN(CAST(write_date AS TIMESTAMP)) AS first_write
  FROM bronze_odoo_crm_lead
  GROUP BY id
) AS f ON l.id = f.id
UNION ALL
SELECT
  'res.partner' AS model,
  p.id AS record_id,
  CAST(p.write_date AS TIMESTAMP) AS latest_write,
  f.first_write,
  p.name AS record_name,
  CAST(NULL AS DOUBLE) AS expected_revenue,
  CAST(NULL AS STRING) AS won_status
FROM res_partner_latest AS p
INNER JOIN (
  SELECT
    id,
    MIN(CAST(write_date AS TIMESTAMP)) AS first_write
  FROM bronze_odoo_res_partner
  GROUP BY id
) AS f ON p.id = f.id;

-- Completeness checks, once per snapshot file (scope = source_file) and once over all its files (scope = '*').
-- Counting distinct values makes the checks insensitive to identical rows uploaded twice; two different end rows
-- (in one file or across files) make the snapshot incomplete. started_at must be exactly YYYY-MM-DD HH:MM:SS.
CREATE TEMPORARY VIEW crm_snapshot_checks AS
WITH scoped AS (
  SELECT
    row_type,
    snapshot_id,
    model,
    started_at,
    expected_count,
    actual_count,
    id,
    source_modified_at,
    source_file AS scope
  FROM bronze_odoo_ids
  UNION ALL
  SELECT
    row_type,
    snapshot_id,
    model,
    started_at,
    expected_count,
    actual_count,
    id,
    source_modified_at,
    '*' AS scope
  FROM bronze_odoo_ids
),

stats AS (
  SELECT
    snapshot_id,
    scope,
    MIN(source_modified_at) AS uploaded_at,
    MAX(model) AS model,
    MAX(started_at) AS started_at,
    MAX(expected_count) AS expected_count,
    MAX(actual_count) AS actual_count,
    COUNT(DISTINCT CASE WHEN row_type = 'id' THEN id END) AS distinct_ids,
    COUNT(DISTINCT CASE WHEN row_type = 'end' THEN COALESCE(CAST(id AS STRING), '-') END) AS end_rows,
    SUM(CASE WHEN row_type = 'id' AND id IS NULL THEN 1 ELSE 0 END) AS ids_missing,
    SUM(CASE WHEN row_type IN ('id', 'end') THEN 0 ELSE 1 END) AS bad_rows,
    CASE
      WHEN
        MIN(model) = MAX(model) AND COUNT(model) = COUNT(*)
        AND MIN(started_at) = MAX(started_at) AND COUNT(started_at) = COUNT(*)
        AND MIN(expected_count) = MAX(expected_count) AND COUNT(expected_count) = COUNT(*)
        AND MIN(actual_count) = MAX(actual_count) AND COUNT(actual_count) = COUNT(*)
        THEN 1
      ELSE 0
    END AS consistent
  FROM scoped
  GROUP BY snapshot_id, scope
)

SELECT
  snapshot_id,
  scope,
  uploaded_at,
  model,
  TRY_CAST(started_at AS TIMESTAMP) AS started_at,
  expected_count,
  actual_count,
  distinct_ids,
  CASE
    WHEN bad_rows > 0 THEN 'unknown row_type'
    WHEN consistent = 0 THEN 'inconsistent metadata'
    WHEN model NOT IN ('crm.lead', 'res.partner') THEN 'unknown model ' || model
    WHEN SUBSTR(snapshot_id, 1, LENGTH(model) + 5) <> (REPLACE(model, '.', '_') || '_ids_')
      THEN 'snapshot id does not match model ' || model
    WHEN
      TRY_CAST(started_at AS TIMESTAMP) IS NULL
      OR TRANSLATE(started_at, '0123456789', '0000000000') <> '0000-00-00 00:00:00'
      THEN 'invalid started_at'
    WHEN end_rows = 0 THEN 'no end row'
    WHEN end_rows > 1 THEN 'more than one end row'
    WHEN ids_missing > 0 THEN 'id row without id'
    WHEN distinct_ids <> expected_count OR actual_count <> expected_count
      THEN 'count mismatch ' || CAST(distinct_ids AS STRING) || '/' || CAST(expected_count AS STRING)
  END AS incomplete_reason
FROM stats;

-- One row per snapshot. uploaded_at is the earliest upload of a file that is complete on its own, so a truncated
-- first copy never moves a snapshot earlier in the upload order. Settings: the row in force at started_at.
CREATE TEMPORARY VIEW crm_snapshots AS
WITH complete_files AS (
  SELECT
    snapshot_id,
    MIN(uploaded_at) AS uploaded_at
  FROM crm_snapshot_checks
  WHERE scope <> '*' AND incomplete_reason IS NULL
  GROUP BY snapshot_id
),

snapshots AS (
  SELECT
    a.snapshot_id,
    a.model,
    a.started_at,
    a.expected_count,
    a.actual_count,
    COALESCE(f.uploaded_at, a.uploaded_at) AS uploaded_at,
    a.incomplete_reason IS NULL AND f.snapshot_id IS NOT NULL AS is_complete,
    COALESCE(a.incomplete_reason, CASE WHEN f.snapshot_id IS NULL THEN 'no file is complete on its own' END)
      AS incomplete_reason
  FROM crm_snapshot_checks AS a
  LEFT JOIN complete_files AS f ON a.snapshot_id = f.snapshot_id
  WHERE a.scope = '*'
)

SELECT
  s.*,
  c.effective_from AS settings_effective_from,
  c.max_removal_share,
  c.clock_margin_minutes,
  s.started_at - c.clock_margin_minutes * INTERVAL '1' MINUTE AS judged_before
FROM snapshots AS s
LEFT JOIN crm_reconcile_settings AS c ON s.started_at >= c.effective_from
QUALIFY ROW_NUMBER() OVER (PARTITION BY s.snapshot_id ORDER BY c.effective_from DESC) = 1;

-- Ids listed by each complete snapshot (out-of-order ones included: their ids still protect records).
CREATE TEMPORARY VIEW crm_snapshot_ids AS
SELECT DISTINCT
  s.snapshot_id,
  s.model,
  s.started_at,
  b.id
FROM bronze_odoo_ids AS b
INNER JOIN crm_snapshots AS s ON b.snapshot_id = s.snapshot_id
WHERE s.is_complete AND b.row_type = 'id';

-- missing(S) for each complete snapshot: records whose latest version predates started_at - margin, absent from S.
CREATE TEMPORARY VIEW crm_snapshot_missing AS
SELECT
  s.snapshot_id,
  s.model,
  s.started_at,
  r.record_id
FROM crm_snapshots AS s
INNER JOIN crm_reconcile_records AS r ON s.model = r.model AND r.latest_write < s.judged_before
LEFT JOIN crm_snapshot_ids AS i ON s.snapshot_id = i.snapshot_id AND r.record_id = i.id
WHERE s.is_complete AND i.id IS NULL;

CREATE OR REFRESH MATERIALIZED VIEW crm_reconcile_snapshot_status (
  CONSTRAINT snapshot_not_held_back EXPECT (status <> 'held_back')
)
COMMENT 'One row per Odoo id snapshot: whether it was applied, held back for operator review (approve it with odoo_extract.py --approve-snapshot) or ignored as incomplete.'
AS WITH complete AS (
  SELECT *
  FROM crm_snapshots
  WHERE is_complete
),

late AS (
  SELECT
    s.snapshot_id,
    MIN(t.snapshot_id) AS newer_snapshot_id
  FROM complete AS s
  INNER JOIN complete AS t
    ON
      s.model = t.model
      AND t.started_at > s.started_at
      AND t.uploaded_at < s.uploaded_at
  GROUP BY s.snapshot_id
),

ordered AS (
  SELECT
    c.*,
    ROW_NUMBER() OVER (PARTITION BY c.model ORDER BY c.started_at, c.snapshot_id) AS seq
  FROM complete AS c
  LEFT JOIN late AS l ON c.snapshot_id = l.snapshot_id
  WHERE l.snapshot_id IS NULL
),

linked AS (
  SELECT
    o.*,
    LAG(o.snapshot_id) OVER (PARTITION BY o.model ORDER BY o.seq) AS predecessor_snapshot_id,
    LAG(o.actual_count) OVER (PARTITION BY o.model ORDER BY o.seq) AS predecessor_count
  FROM ordered AS o
),

dropped_since_previous AS (
  SELECT
    o.snapshot_id,
    COUNT(*) AS dropped
  FROM linked AS o
  INNER JOIN crm_snapshot_ids AS p ON o.predecessor_snapshot_id = p.snapshot_id
  LEFT JOIN crm_snapshot_ids AS c ON o.snapshot_id = c.snapshot_id AND p.id = c.id
  WHERE c.id IS NULL
  GROUP BY o.snapshot_id
),

old_records AS (
  SELECT
    o.snapshot_id,
    COUNT(*) AS old_count,
    SUM(CASE WHEN c.id IS NULL THEN 1 ELSE 0 END) AS old_absent
  FROM linked AS o
  INNER JOIN crm_reconcile_records AS r ON o.model = r.model AND r.first_write < o.judged_before
  LEFT JOIN crm_snapshot_ids AS c ON o.snapshot_id = c.snapshot_id AND r.record_id = c.id
  GROUP BY o.snapshot_id
),

-- An approval counts from its earliest approved_at. One that cannot be ordered (approved_at not
-- YYYY-MM-DD HH:MM:SS) has no effect. An approval of a snapshot made after a later snapshot of the same model was
-- approved has no effect either: that later approval already bypassed it, and approving it now would turn it
-- superseded and backdate detections (FR-020, plan I3). approved_at has whole seconds, so equal times are ordered
-- by the upload time of the approval file (source_modified_at; approval files are never overwritten, so a full
-- refresh sees the same times). If both are equal, the later snapshot's approval wins and a bypass is never undone.
valid_approvals AS (
  SELECT
    snapshot_id,
    model,
    TRY_CAST(approved_at AS TIMESTAMP) AS approved_ts,
    source_modified_at
  FROM bronze_odoo_snapshot_approvals
  WHERE
    TRANSLATE(approved_at, '0123456789', '0000000000') = '0000-00-00 00:00:00'
    AND TRY_CAST(approved_at AS TIMESTAMP) IS NOT NULL
),

earliest_approvals AS (
  SELECT
    v.*,
    MIN(v.approved_ts) OVER (PARTITION BY v.snapshot_id, v.model) AS first_approved_at
  FROM valid_approvals AS v
),

approvals AS (
  SELECT
    o.snapshot_id,
    o.model,
    o.seq,
    e.first_approved_at,
    MIN(e.source_modified_at) AS first_uploaded_at
  FROM linked AS o
  INNER JOIN earliest_approvals AS e
    ON o.snapshot_id = e.snapshot_id AND o.model = e.model AND e.approved_ts = e.first_approved_at
  GROUP BY o.snapshot_id, o.model, o.seq, e.first_approved_at
),

approval_order AS (
  SELECT
    a.snapshot_id,
    a.first_approved_at,
    COUNT(l.snapshot_id) > 0 AS is_approved_too_late
  FROM approvals AS a
  LEFT JOIN approvals AS l
    ON
      a.model = l.model
      AND l.seq > a.seq
      AND NOT COALESCE(
        a.first_approved_at < l.first_approved_at
        OR (a.first_approved_at = l.first_approved_at AND a.first_uploaded_at < l.first_uploaded_at),
        FALSE
      )
  GROUP BY a.snapshot_id, a.first_approved_at
),

measured AS (
  SELECT
    o.*,
    CASE WHEN o.seq = 1 THEN 'lakehouse_first' ELSE 'previous_snapshot' END AS threshold_basis,
    CASE WHEN o.seq = 1 THEN COALESCE(r.old_absent, 0) ELSE COALESCE(d.dropped, 0) END AS threshold_count,
    CASE WHEN o.seq = 1 THEN o.actual_count ELSE o.predecessor_count END AS threshold_base,
    COALESCE(r.old_count, 0) > 0 AS has_old_records,
    COALESCE(NOT a.is_approved_too_late, FALSE) AS is_approved,
    COALESCE(a.is_approved_too_late, FALSE) AS is_approved_too_late
  FROM linked AS o
  LEFT JOIN dropped_since_previous AS d ON o.snapshot_id = d.snapshot_id
  LEFT JOIN old_records AS r ON o.snapshot_id = r.snapshot_id
  LEFT JOIN approval_order AS a ON o.snapshot_id = a.snapshot_id
),

verdict AS (
  SELECT
    m.*,
    CASE WHEN m.threshold_base > 0 THEN m.threshold_count / m.threshold_base END AS threshold_share,
    (m.actual_count = 0 AND (m.threshold_base > 0 OR m.has_old_records))
    OR (m.threshold_count > m.max_removal_share * m.threshold_base) AS exceeds_threshold
  FROM measured AS m
),

chain AS (
  SELECT
    v.*,
    MAX(CASE WHEN v.exceeds_threshold AND NOT v.is_approved THEN v.seq END)
      OVER (PARTITION BY v.model ORDER BY v.seq ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
      AS last_block_seq,
    MAX(CASE WHEN v.is_approved THEN v.seq END)
      OVER (PARTITION BY v.model ORDER BY v.seq ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
      AS last_approval_seq
  FROM verdict AS v
),

held AS (
  SELECT
    c.*,
    c.last_block_seq IS NOT NULL AND (c.last_approval_seq IS NULL OR c.last_approval_seq < c.last_block_seq)
      AS is_held
  FROM chain AS c
),

decided AS (
  SELECT
    h.*,
    MAX(CASE WHEN NOT h.is_held THEN h.seq END) OVER (PARTITION BY h.model) AS deciding_seq,
    b.snapshot_id AS blocking_snapshot_id
  FROM held AS h
  LEFT JOIN held AS b ON h.model = b.model AND h.last_block_seq = b.seq
),

lakehouse AS (
  SELECT
    model,
    COUNT(*) AS records_in_lakehouse
  FROM crm_reconcile_records
  GROUP BY model
),

judged AS (
  SELECT
    s.snapshot_id,
    COUNT(*) AS records_judged
  FROM crm_snapshots AS s
  INNER JOIN crm_reconcile_records AS r ON s.model = r.model AND r.latest_write < s.judged_before
  WHERE s.is_complete
  GROUP BY s.snapshot_id
),

missing AS (
  SELECT
    snapshot_id,
    COUNT(*) AS missing_count
  FROM crm_snapshot_missing
  GROUP BY snapshot_id
),

classified AS (
  SELECT
    s.model,
    s.snapshot_id,
    s.started_at,
    s.expected_count,
    s.actual_count,
    s.uploaded_at,
    s.is_complete,
    l.snapshot_id IS NOT NULL AS is_out_of_order,
    d.seq,
    d.predecessor_snapshot_id,
    d.threshold_basis,
    d.threshold_count,
    d.threshold_base,
    d.threshold_share,
    s.max_removal_share,
    s.clock_margin_minutes,
    s.settings_effective_from,
    d.exceeds_threshold,
    COALESCE(d.is_approved, FALSE) AS is_approved,
    COALESCE(d.is_approved_too_late, FALSE) AS is_approved_too_late,
    CASE WHEN d.is_held THEN d.blocking_snapshot_id END AS held_by_snapshot_id,
    CASE WHEN s.is_complete THEN COALESCE(h.records_in_lakehouse, 0) END AS records_in_lakehouse,
    CASE WHEN s.is_complete THEN COALESCE(j.records_judged, 0) END AS records_judged,
    CASE WHEN s.is_complete THEN COALESCE(m.missing_count, 0) END AS missing_count,
    CASE
      WHEN NOT s.is_complete THEN 'incomplete_ignored'
      WHEN l.snapshot_id IS NOT NULL THEN 'out_of_order_ignored'
      WHEN d.is_held AND (d.deciding_seq IS NULL OR d.seq > d.deciding_seq) THEN 'held_back'
      WHEN d.is_held THEN 'bypassed'
      WHEN d.seq = d.deciding_seq THEN 'applied'
      ELSE 'superseded'
    END AS status,
    s.incomplete_reason,
    l.newer_snapshot_id,
    d.blocking_snapshot_id,
    d.deciding_seq
  FROM crm_snapshots AS s
  LEFT JOIN late AS l ON s.snapshot_id = l.snapshot_id
  LEFT JOIN decided AS d ON s.snapshot_id = d.snapshot_id
  LEFT JOIN lakehouse AS h ON s.model = h.model
  LEFT JOIN judged AS j ON s.snapshot_id = j.snapshot_id
  LEFT JOIN missing AS m ON s.snapshot_id = m.snapshot_id
),

described AS (
  SELECT
    c.*,
    CASE
      WHEN c.actual_count = 0 AND c.exceeds_threshold THEN 'empty snapshot'
      WHEN c.threshold_basis = 'previous_snapshot'
        THEN
          'dropped ' || CAST(c.threshold_count AS STRING) || ' of ' || CAST(c.threshold_base AS STRING)
          || ' ids listed by ' || c.predecessor_snapshot_id
          || COALESCE(' (' || CAST(ROUND(100 * c.threshold_share, 1) AS STRING) || '%)', '')
      WHEN c.threshold_basis = 'lakehouse_first'
        THEN
          'first snapshot: lacks ' || CAST(c.threshold_count AS STRING) || ' judged lakehouse records, '
          || CAST(c.threshold_base AS STRING) || ' listed'
          || COALESCE(' (' || CAST(ROUND(100 * c.threshold_share, 1) AS STRING) || '%)', '')
    END AS measure,
    REGEXP_REPLACE(CAST(CAST(c.max_removal_share * 100 AS DOUBLE) AS STRING), '[.]0$', '') || '%' AS limit_text,
    '; bypassed by a later approval'
    || CASE WHEN c.is_approved_too_late THEN '; its own approval came later and has no effect' ELSE '' END
      AS bypass_text
  FROM classified AS c
)

SELECT
  model,
  snapshot_id,
  started_at,
  expected_count,
  actual_count,
  uploaded_at,
  is_complete,
  is_out_of_order,
  seq,
  predecessor_snapshot_id,
  threshold_basis,
  threshold_count,
  threshold_base,
  threshold_share,
  max_removal_share,
  clock_margin_minutes,
  settings_effective_from,
  exceeds_threshold,
  is_approved,
  held_by_snapshot_id,
  records_in_lakehouse,
  records_judged,
  missing_count,
  status,
  CASE
    WHEN status = 'incomplete_ignored' THEN incomplete_reason
    WHEN status = 'out_of_order_ignored' THEN 'uploaded after newer ' || newer_snapshot_id
    WHEN status IN ('held_back', 'bypassed') AND blocking_snapshot_id <> snapshot_id
      THEN
        'follows held-back ' || blocking_snapshot_id
        || CASE WHEN status = 'bypassed' THEN bypass_text ELSE '' END
    WHEN status IN ('held_back', 'bypassed') AND measure = 'empty snapshot'
      THEN measure || CASE WHEN status = 'bypassed' THEN bypass_text ELSE '' END
    WHEN status IN ('held_back', 'bypassed')
      THEN
        measure || ' > ' || limit_text
        || CASE WHEN status = 'bypassed' THEN bypass_text ELSE '' END
    WHEN is_approved AND exceeds_threshold THEN 'approved: ' || measure
    WHEN status = 'applied' THEN 'deciding snapshot: ' || measure
    ELSE 'superseded by a later snapshot: ' || measure
  END AS reason
FROM described;

-- Records the deciding snapshot of their model no longer lists (data-model §5.1). A record listed by any later
-- complete snapshot, whatever its status, is kept: evidence that a record exists always protects it.
CREATE TEMPORARY VIEW crm_deleted_ids AS
WITH last_listed AS (
  SELECT
    model,
    id AS record_id,
    MAX(started_at) AS last_listed_at
  FROM crm_snapshot_ids
  GROUP BY model, id
)

SELECT
  m.model,
  m.record_id
FROM crm_snapshot_missing AS m
INNER JOIN crm_reconcile_snapshot_status AS d ON m.snapshot_id = d.snapshot_id
LEFT JOIN last_listed AS l ON m.model = l.model AND m.record_id = l.record_id
WHERE d.status = 'applied' AND (l.last_listed_at IS NULL OR l.last_listed_at <= d.started_at);

-- ============ SILVER: current version, typed ============

CREATE OR REFRESH MATERIALIZED VIEW silver_crm_opportunities (
  CONSTRAINT revenue_not_negative EXPECT (expected_revenue >= 0) ON VIOLATION DROP ROW,
  CONSTRAINT has_customer EXPECT (customer_id IS NOT NULL)
)
COMMENT 'Current state of each Odoo opportunity, archived ones included; opportunities deleted in Odoo are removed (see deleted_crm_records). expected_revenue = expected monthly contract value in USD'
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
FROM crm_lead_latest AS l
WHERE NOT EXISTS (
  SELECT 1
  FROM crm_deleted_ids AS d
  WHERE d.model = 'crm.lead' AND d.record_id = l.id
);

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

CREATE OR REFRESH MATERIALIZED VIEW dim_crm_customer
COMMENT 'Business customers from Odoo (companies), current version, with industry; companies deleted in Odoo are removed (see deleted_crm_records)'
AS SELECT
  l.id AS customer_id,
  l.name AS customer_name,
  l.city,
  l.country_id_name AS country,
  i.industry,
  l.active
FROM res_partner_latest l
LEFT JOIN dim_crm_industry i ON i.industry_id = try_element_at(l.category_id, 1)
WHERE NOT EXISTS (
  SELECT 1
  FROM crm_deleted_ids AS d
  WHERE d.model = 'res.partner' AND d.record_id = l.id
);

-- ============ GOLD: CRM joined with the retail model ============

CREATE OR REFRESH MATERIALIZED VIEW gold_crm_opportunities
COMMENT 'B2B opportunities from Odoo CRM with customer industry and the store and region that serve them. Amounts are expected monthly contract values in USD'
AS WITH opportunity_store AS (
  SELECT x.opportunity_id, MIN(t.store_id) AS store_id
  FROM (SELECT opportunity_id, explode(tag_ids) AS tag_id FROM silver_crm_opportunities) x
  JOIN dim_crm_tag t ON t.tag_id = x.tag_id
  WHERE t.store_id IS NOT NULL
  GROUP BY x.opportunity_id
)
SELECT
  o.opportunity_id,
  o.opportunity_name,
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

-- ============ AUDIT: records removed because Odoo no longer lists them ============
-- One row per record that an applied or superseded snapshot no longer lists (data-model §5.2). detected_at is the
-- started_at of the first such snapshot in the record's current deletion streak, so it does not move on reruns,
-- full refreshes, lakehouse growth or later snapshots that also lack the record.

CREATE OR REFRESH MATERIALIZED VIEW deleted_crm_records (
  model STRING,
  record_id BIGINT,
  record_name STRING,
  expected_revenue DOUBLE,
  status STRING,
  last_odoo_write_date TIMESTAMP,
  detected_at TIMESTAMP,
  detection_date DATE,
  detected_by_snapshot_id STRING,
  is_deleted BOOLEAN,
  restored_at TIMESTAMP,
  restored_by_snapshot_id STRING,
  removal_reason STRING COMMENT 'deleted (crm.lead): the record no longer exists in Odoo. deleted_or_left_scope (res.partner): deleted, or no longer flagged as a company in Odoo, which is outside the extract''s scope.'
)
COMMENT 'Odoo opportunities and companies removed from the CRM tables because the latest applied id snapshot no longer lists them. For res.partner, removal_reason = deleted_or_left_scope: the company was deleted in Odoo or is no longer a company.'
AS WITH counted AS (
  SELECT
    m.model,
    m.record_id,
    m.snapshot_id,
    m.started_at
  FROM crm_snapshot_missing AS m
  INNER JOIN crm_reconcile_snapshot_status AS s ON m.snapshot_id = s.snapshot_id
  WHERE s.status IN ('applied', 'superseded')
),

streak_end AS (
  SELECT
    model,
    record_id,
    MAX(started_at) AS last_missing_at
  FROM counted
  GROUP BY model, record_id
),

streak AS (
  SELECT
    e.model,
    e.record_id,
    e.last_missing_at,
    MAX(i.started_at) AS last_seen_before
  FROM streak_end AS e
  LEFT JOIN crm_snapshot_ids AS i
    ON e.model = i.model AND e.record_id = i.id AND i.started_at < e.last_missing_at
  GROUP BY e.model, e.record_id, e.last_missing_at
),

detected AS (
  SELECT
    c.model,
    c.record_id,
    c.started_at AS detected_at,
    c.snapshot_id AS detected_by_snapshot_id
  FROM counted AS c
  INNER JOIN streak AS k ON c.model = k.model AND c.record_id = k.record_id
  WHERE
    (k.last_seen_before IS NULL OR c.started_at > k.last_seen_before)
    AND c.started_at <= k.last_missing_at
  QUALIFY ROW_NUMBER() OVER (PARTITION BY c.model, c.record_id ORDER BY c.started_at, c.snapshot_id) = 1
),

restored AS (
  SELECT
    k.model,
    k.record_id,
    i.started_at AS restored_at,
    i.snapshot_id AS restored_by_snapshot_id
  FROM streak AS k
  INNER JOIN crm_snapshot_ids AS i
    ON k.model = i.model AND k.record_id = i.id AND i.started_at > k.last_missing_at
  QUALIFY ROW_NUMBER() OVER (PARTITION BY k.model, k.record_id ORDER BY i.started_at, i.snapshot_id) = 1
)

SELECT
  d.model,
  d.record_id,
  r.record_name,
  r.expected_revenue,
  r.won_status AS status,
  r.latest_write AS last_odoo_write_date,
  d.detected_at,
  CAST(d.detected_at AS DATE) AS detection_date,
  d.detected_by_snapshot_id,
  x.record_id IS NOT NULL AS is_deleted,
  t.restored_at,
  t.restored_by_snapshot_id,
  CASE WHEN d.model = 'crm.lead' THEN 'deleted' ELSE 'deleted_or_left_scope' END AS removal_reason
FROM detected AS d
INNER JOIN crm_reconcile_records AS r ON d.model = r.model AND d.record_id = r.record_id
LEFT JOIN restored AS t ON d.model = t.model AND d.record_id = t.record_id
LEFT JOIN crm_deleted_ids AS x ON d.model = x.model AND d.record_id = x.record_id;
