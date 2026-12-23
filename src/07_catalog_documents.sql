-- Databricks notebook source
-- F15: the search document of each product. The notebook 07_catalog_vector_index.py cuts the text between the two
-- markers below with extract_text_rule (catalog_search_lib) and runs it as the source of INSERT OVERWRITE into
-- dim_product_catalog; it never runs this whole file. The DuckDB tests run the same text. Put no CREATE or INSERT in
-- this file.
--
-- The rule reads the relation catalog_inputs (product_id, product_name, category, description). The notebook defines it as a
-- temporary view over dim_product; dim_product has no description column yet, so the view supplies a NULL string.
-- search_text = name, category and description, each trimmed, joined by single spaces; a blank description is left out.

-- text rule begin
SELECT
  product_id,
  product_name,
  category,
  description,
  TRIM(CONCAT_WS(' ', NULLIF(TRIM(product_name), ''), NULLIF(TRIM(category), ''), NULLIF(TRIM(description), ''))) AS search_text
FROM catalog_inputs
-- text rule end
