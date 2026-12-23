# Quickstart: validate the lineage walkthrough

## A. Offline (no workspace)

1. `pip install -r requirements-dev.txt`
2. `pytest tests/lineage` : the queries of `src/10_lineage_walkthrough.sql` on made-up records (empty result, depth,
   shortcut, cycle, readers, file steps, one row per step, other schema ignored); expected lists against `src/`;
   documents (links, pending screenshots, no `DEFAULT` profile).
3. `ruff check .`, `sqlfluff lint src`.
4. Read README "Reading lineage" and answer: what does a change to the event schema affect, does the stream feed the
   gold tables, which outputs need a manual check (SC-005).

Expected: FR-016, SC-006. This checks the query logic and the text, not what Databricks records.

## B. Workspace (NOT RUN until a workspace is named; see `gates.md`)

1. One full `retail_daily` run (`-t open` on a workspace without account groups); open the dashboard once.
2. Smoke test ([contracts/smoke-test.md](./contracts/smoke-test.md)); record L1. No result yet: wait and retry, latency
   is not documented.
3. Run `src/10_lineage_walkthrough.sql` on a SQL warehouse; compare with [data-model.md](./data-model.md); time it
   (SC-002 to SC-004, gates L2 to L6, L8).
4. Follow `docs/lineage/README.md`; take the screenshots from that workspace (L7).

Never use the `DEFAULT` profile; none of the steps needs a CLI profile if run in the workspace UI.
