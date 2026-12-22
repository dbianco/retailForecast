-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 01d - Grants of the observer principal (F13)
-- MAGIC
-- MAGIC Run on demand, as the job `grant_observer` of the `stream/` bundle, after `01c_stream_reconciliation.sql` (run it again
-- MAGIC whenever that file ran). `retail-stream-observer` is a service principal created by a workspace admin, in no retail
-- MAGIC group. It gets the catalog, the schema and the two chain-wide views, nothing else; `CAN USE` on the warehouse is a
-- MAGIC permission set in the UI. **Not run in a workspace yet.**

-- COMMAND ----------

-- Fail loudly before granting anything if the variable was forgotten.
SELECT assert_true(:observer_principal_id != '',
                   'observer_principal_id must be set before running grant_observer');

-- COMMAND ----------

-- Format guards on the three values that get concatenated into EXECUTE IMMEDIATE below:
-- observer_principal_id is a Databricks service principal application id (UUID, 36 chars, lowercase hex + dashes);
-- catalog and schema are Unity Catalog identifiers (letters, digits, underscore). An attacker who can set --var
-- already has deploy authority, so this is defence-in-depth, not a primary security boundary — but it closes an
-- obvious SQL-injection-via-string-concat finding and makes the backticked identifier safe by construction.
SELECT assert_true(:observer_principal_id RLIKE '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
                   'observer_principal_id must be a Databricks application id (UUID lowercase, 36 chars)');
SELECT assert_true(:catalog RLIKE '^[A-Za-z_][A-Za-z0-9_]*$',
                   'catalog must be a Unity Catalog identifier (letters, digits, underscore; first char not a digit)');
SELECT assert_true(:schema RLIKE '^[A-Za-z_][A-Za-z0-9_]*$',
                   'schema must be a Unity Catalog identifier (letters, digits, underscore; first char not a digit)');

-- COMMAND ----------

USE CATALOG IDENTIFIER(:catalog);

-- COMMAND ----------

USE SCHEMA IDENTIFIER(:schema);

-- COMMAND ----------

-- A GRANT takes no parameter marker as its principal, so each statement is built from session variables.
DECLARE OR REPLACE VARIABLE sp STRING;
DECLARE OR REPLACE VARIABLE cat STRING;
DECLARE OR REPLACE VARIABLE sch STRING;
SET VAR sp = :observer_principal_id;
SET VAR cat = :catalog;
SET VAR sch = :schema;

-- COMMAND ----------

EXECUTE IMMEDIATE 'GRANT USE CATALOG ON CATALOG `' || cat || '` TO `' || sp || '`';
EXECUTE IMMEDIATE 'GRANT USE SCHEMA ON SCHEMA `' || cat || '`.`' || sch || '` TO `' || sp || '`';
EXECUTE IMMEDIATE 'GRANT SELECT ON `' || cat || '`.`' || sch || '`.v_stream_reconciliation_health TO `' || sp || '`';
EXECUTE IMMEDIATE 'GRANT SELECT ON `' || cat || '`.`' || sch || '`.v_sales_stream_status TO `' || sp || '`';
