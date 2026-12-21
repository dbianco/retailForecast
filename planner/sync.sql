-- Run after registering Lakebase as planner_db in Unity Catalog.
CREATE OR REPLACE TABLE workspace.retail_demo.gold_forecast_approved AS
SELECT store_id, category, week, original, adjusted, reason, actor, recorded_at
FROM planner_db.public.forecast_events WHERE approved;
