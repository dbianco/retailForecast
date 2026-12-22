# Review — tasks — 2026-12-22

verdict: PASS

## Summary
The tasks cover the F12 entry and settle all six plan review warnings with no blocking contradiction, leaving a few execution and verification details to tighten during implementation.

## Findings
- category: gaps
  severity: warn
  detail: T013 runs quickstart V1 ("compare the table count with the adapter's run summary") and V2 ("take `ingested_at - broker_timestamp`"), but the tools that print these arrive later: `make f12-reconcile` in T019/T021, and the "one-line local Spark read given in `README.md`" (Phase 3 checkpoint) belongs to the README section of T015, which no task text asks to include it. Name the read command in T013 or T015, ahead of T013.
- category: gaps
  severity: warn
  detail: T024 implements `src/stream_lag_lib.py`, including "the workspace source reading the status view rows" through a SQL warehouse (T023, contracts/lag.md `SOURCE=workspace WAREHOUSE_ID=<id>`), but T004 lists only `pyspark`, `delta-spark` and `confluent-kafka` in `requirements-stream.txt`. No task declares the warehouse client dependency (for example `databricks-sdk`, today only in `odoo/requirements.txt`), and F13 calls the same function.
- category: gaps
  severity: warn
  detail: T028 defines "job `stream_reconciliation` running `01c` with `catalog` and `schema` parameters", while T018 does not say that `src/01c_stream_reconciliation.sql` is a Databricks notebook (`-- Databricks notebook source`), as the `.sql` files run by `notebook_task` in `databricks.yml` are. A plain SQL file would need a `sql_task` with a warehouse id, which is not among the bundle variables of contracts/configuration.md. State the task type and file format; the path ships NOT RUN, so no test would catch it.
- category: gaps
  severity: warn
  detail: T013 runs V8 ("stop the registry, publish" expecting "exit 1, no `decode_error` rows") against an ingest that may already have the writer schema cached by the Schema Registry client, in which case the new records decode and the query does not fail. Say that V8 starts the ingest (or publishes an uncached schema id) after the registry is stopped. The T006 fake-client case still covers the error rule itself.
- category: coherence
  severity: warn
  detail: W2 records reachability as "(a-network)", separate from (a), and "these decisions override the design documents", but T002's list of documents to align omits `research.md`, whose R1 still says "reachability of Confluent Cloud becomes part of T001 (a)". plan.md's "Free Edition check" ("T001 (a) checks it") should also be covered by the T002 edit of `FEATURE/plan.md`.

## Checklist
- Coverage of F12 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
