CREATE TABLE IF NOT EXISTS forecast_events (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  store_id TEXT NOT NULL,
  category TEXT NOT NULL,
  week DATE NOT NULL,
  original NUMERIC NOT NULL CHECK(original >= 0),
  adjusted NUMERIC NOT NULL CHECK(adjusted >= 0 AND adjusted <= 100000000),
  reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 500),
  actor TEXT NOT NULL,
  recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  approved BOOLEAN NOT NULL
);
CREATE INDEX IF NOT EXISTS forecast_history ON forecast_events(store_id,category,week,id DESC);
CREATE UNIQUE INDEX IF NOT EXISTS final_week ON forecast_events(store_id,category,week) WHERE approved;
CREATE OR REPLACE FUNCTION guard_final_week() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_advisory_xact_lock(hashtext(NEW.store_id),hashtext(NEW.category || NEW.week::text));
  IF EXISTS (SELECT FROM forecast_events WHERE store_id=NEW.store_id AND category=NEW.category
    AND week=NEW.week AND approved) THEN
    RAISE EXCEPTION 'Week already approved';
  END IF;
  RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS immutable_week ON forecast_events;
CREATE TRIGGER immutable_week BEFORE INSERT ON forecast_events FOR EACH ROW EXECUTE FUNCTION guard_final_week();
