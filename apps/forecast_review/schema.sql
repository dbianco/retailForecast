-- Postgres (Lakebase) schema of the forecast review app (F9). Idempotent: the app runs it at every start, in one
-- transaction and under an advisory lock (see change_store.ensure_schema).
-- SQLSTATE FR001: the line is already approved. SQLSTATE FR002: the version is not the next one of the line.

CREATE SCHEMA IF NOT EXISTS forecast_review;

CREATE TABLE IF NOT EXISTS forecast_review.change_record (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id uuid NOT NULL,
    store_id text NOT NULL,
    region text NOT NULL,
    category text NOT NULL,
    week_start date NOT NULL,
    version integer NOT NULL,
    action text NOT NULL,
    original_value numeric(12, 1) NOT NULL,
    new_value integer NOT NULL,
    model_value numeric(12, 1) NOT NULL,
    model_low numeric(12, 1) NOT NULL,
    model_high numeric(12, 1) NOT NULL,
    reason text,
    forecast_run_id text NOT NULL,
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT change_record_request_key UNIQUE (request_id),
    CONSTRAINT change_record_version_key UNIQUE (store_id, category, week_start, version),
    CONSTRAINT change_record_monday CHECK (extract(isodow FROM week_start) = 1),
    CONSTRAINT change_record_version_positive CHECK (version >= 1),
    CONSTRAINT change_record_action CHECK (action IN ('adjust', 'approve')),
    CONSTRAINT change_record_value CHECK (
        (action = 'adjust' AND new_value BETWEEN 0 AND 100000) OR (action = 'approve' AND new_value >= 0)
    ),
    CONSTRAINT change_record_reason CHECK (
        (action = 'adjust' AND reason IS NOT NULL AND char_length(btrim(reason, E' \t\n\r')) >= 1 AND char_length(reason) <= 500)
        OR (action = 'approve' AND reason IS NULL)
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS change_record_one_approval
    ON forecast_review.change_record (store_id, category, week_start) WHERE action = 'approve';

CREATE OR REPLACE FUNCTION forecast_review.check_new_record() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    latest integer;
    approved boolean;
BEGIN
    SELECT coalesce(max(version), 0), coalesce(bool_or(action = 'approve'), false)
      INTO latest, approved
      FROM forecast_review.change_record
     WHERE store_id = NEW.store_id AND category = NEW.category AND week_start = NEW.week_start;
    IF approved THEN
        RAISE EXCEPTION 'the line is already approved' USING ERRCODE = 'FR001';
    END IF;
    IF NEW.version <> latest + 1 THEN
        RAISE EXCEPTION 'version % does not follow version %', NEW.version, latest USING ERRCODE = 'FR002';
    END IF;
    RETURN NEW;
END
$$;

CREATE OR REPLACE TRIGGER change_record_check_new
    BEFORE INSERT ON forecast_review.change_record
    FOR EACH ROW EXECUTE FUNCTION forecast_review.check_new_record();

CREATE OR REPLACE FUNCTION forecast_review.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'change records are append-only';
END
$$;

CREATE OR REPLACE TRIGGER change_record_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON forecast_review.change_record
    FOR EACH STATEMENT EXECUTE FUNCTION forecast_review.reject_change();

-- One row per approved line. The columns are those of gold_forecast_approved, except synced_at.
CREATE OR REPLACE VIEW forecast_review.approved_line AS
SELECT
    a.store_id,
    a.region,
    a.category,
    a.week_start,
    a.model_value::double precision AS model_value,
    a.model_low::double precision AS forecast_p10,
    a.model_high::double precision AS forecast_p90,
    a.new_value::bigint AS approved_value,
    (j.id IS NOT NULL) AS was_adjusted,
    j.reason AS latest_reason,
    j.created_by AS adjusted_by,
    j.created_at AS adjusted_at,
    a.created_by AS approved_by,
    a.created_at AS approved_at,
    a.forecast_run_id
FROM forecast_review.change_record AS a
LEFT JOIN LATERAL (
    SELECT r.id, r.reason, r.created_by, r.created_at
    FROM forecast_review.change_record AS r
    WHERE r.store_id = a.store_id AND r.category = a.category AND r.week_start = a.week_start AND r.action = 'adjust'
    ORDER BY r.version DESC
    LIMIT 1
) AS j ON true
WHERE a.action = 'approve';
