-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 05 - Access control: functions
-- MAGIC
-- MAGIC Region-based access (F7). Runs before the pipeline, as the job task `access_functions`, because the pipeline tables name
-- MAGIC these functions in their row filters and column mask. `05c_apply_access.sql` adds the filters of the tables that
-- MAGIC notebooks write and the grants, at the end of the job.
-- MAGIC
-- MAGIC Groups (a workspace admin creates and fills them): `retail-hq` sees everything; `retail-region-<region in lowercase>`
-- MAGIC (amba, centro, cuyo, noa, patagonia, costa) sees its region. Everyone else sees no rows.
-- MAGIC
-- MAGIC The identity that runs the job and owns the pipeline must be in `retail-hq`: a refresh reads the filtered tables with the
-- MAGIC owner's groups, so any other identity would build partial tables. The first statement stops the job in that case.

-- COMMAND ----------

SELECT assert_true(is_account_group_member('retail-hq'), 'Pipeline owner must be in retail-hq');

-- COMMAND ----------

-- A NULL or unknown region is visible to HQ only; a new region works as soon as its group exists.
CREATE OR REPLACE FUNCTION workspace.retail_demo.retail_can_see_region(region STRING)
RETURNS BOOLEAN
COMMENT 'Row filter: true for retail-hq, or for a member of the group of the region'
RETURN coalesce(
  is_account_group_member('retail-hq') OR is_account_group_member(concat('retail-region-', lower(region))),
  false
);

-- COMMAND ----------

CREATE OR REPLACE FUNCTION workspace.retail_demo.retail_can_see_any_region(regions ARRAY<STRING>)
RETURNS BOOLEAN
COMMENT 'Row filter for rows of several regions: true for retail-hq, or for a member of the group of any listed region'
RETURN coalesce(
  is_account_group_member('retail-hq')
  OR exists(regions, r -> is_account_group_member(concat('retail-region-', lower(r)))),
  false
);

-- COMMAND ----------

CREATE OR REPLACE FUNCTION workspace.retail_demo.retail_mask_email(email STRING)
RETURNS STRING
COMMENT 'Column mask: the email for retail-hq, *** for everyone else'
RETURN CASE
  WHEN is_account_group_member('retail-hq') THEN email
  WHEN email IS NULL THEN NULL
  ELSE '***'
END;
