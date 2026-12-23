# Contract: deployment

- The Vector Search endpoint and index are **not** bundle resources: `07_catalog_vector_index.py` creates them when absent (research R3). `databricks bundle validate` therefore passes on a workspace without the service (FR-015).
- No job task; the notebook is run by hand, so `retail_daily` is unchanged (decision D2). `databricks.yml` is not changed by F15.
- The main bundle names no service principal, group or run-as identity. `tests/catalog_search/test_catalog_bundle.py` checks this.
- `05c_apply_access.sql` adds `dim_product_catalog` and `dim_product_embedding` to its completeness check and grants `SELECT` object by object to the seven groups. The index itself is not granted by this repository; access to it is gate V4.
- CI runs the new tests through the existing pytest step; `apps/catalog_search/` joins the coverage sources (`app.py` excluded like F9).
- No step, script or example uses the `DEFAULT` profile; the user names one.
