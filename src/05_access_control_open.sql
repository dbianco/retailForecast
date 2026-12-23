-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 05 - Access control: functions, OPEN mode
-- MAGIC
-- MAGIC **Warning: there is no regional access control in this mode.** Every workspace user sees every region and every customer
-- MAGIC email. Use it for demos and tutorials only.
-- MAGIC
-- MAGIC Runs as the job task `access_functions_open` when the bundle variable `access_mode` is `open` (F7b), for workspaces that
-- MAGIC cannot have account groups. It defines the functions of `05_access_control.sql` with the same names and signatures and
-- MAGIC permissive bodies, so the row filters and the column mask stay attached and allow everything.

-- COMMAND ----------

CREATE OR REPLACE FUNCTION workspace.retail_demo.retail_can_see_region(region STRING)
RETURNS BOOLEAN
COMMENT 'Row filter, OPEN access mode: true for every row, no regional access control'
RETURN true;

-- COMMAND ----------

CREATE OR REPLACE FUNCTION workspace.retail_demo.retail_can_see_any_region(regions ARRAY<STRING>)
RETURNS BOOLEAN
COMMENT 'Row filter for rows of several regions, OPEN access mode: true for every row, no regional access control'
RETURN true;

-- COMMAND ----------

CREATE OR REPLACE FUNCTION workspace.retail_demo.retail_mask_email(email STRING)
RETURNS STRING
COMMENT 'Column mask, OPEN access mode: the email unchanged for every user'
RETURN email;
